"""
Config loader with provenance registry (piece 1).

Operationalises the principle "every number has a source". A scenario is read
from a YAML file where each field is either a plain scalar or a tagged record:

    faradaic_efficiency: {value: 0.85, std: 0.04, tier: LAB_VALIDATED, source: "doi:..."}
    capex_total:         {value: 4.2e7, std: 1.5e7, tier: ESTIMATED, source: "NREL TEA 2024"}
    reaction: methanol            # selects stoichiometry (n, M, m_co2) from REACTIONS

The loader returns (Scenario, ProvenanceRegistry). The registry can:
  * render a provenance table (what fed each output, and how trustworthy);
  * AUTO-DERIVE the Monte-Carlo distributions from the tiers -- the tier is the
    noise model, so provenance and uncertainty are not specified twice.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import dataclasses
from typing import Dict, List, Tuple, Optional
import yaml

from .schema import Quantity, DataTier, REACTIONS, RXN_METHANOL, RXN_FORMATE, RXN_CO
from .techno_economic import Scenario
from .thermal import ThermalScenario
from .reactions import ROUTES, THERMAL, get_route


# Human-friendly aliases -> canonical reaction objects.
_REACTION_ALIASES = {
    "methanol": RXN_METHANOL, "ch3oh": RXN_METHANOL, "meoh": RXN_METHANOL,
    "formate": RXN_FORMATE, "formic": RXN_FORMATE, "hcooh": RXN_FORMATE,
    "co": RXN_CO, "carbon_monoxide": RXN_CO,
}


# Scenario fields whose stoichiometry comes from the chosen reaction, not the YAML.
_REACTION_DERIVED = {"n_electrons", "molar_mass_prod", "m_co2"}
_THERMAL_DERIVED = {"molar_mass_prod", "m_co2", "m_h2", "h2_per_carbon"}
# Fields that must stay scalar (feed the CRF) and are never treated as uncertain.
_SCALAR_ONLY = {"disc_rate", "lifetime_yr", "rectifier_eff"}


@dataclass
class ProvenanceRegistry:
    """field name -> Quantity(value, std, tier, source). The single source of
    truth for 'where did this number come from and how much do we trust it'."""
    entries: Dict[str, Quantity] = field(default_factory=dict)

    def add(self, name: str, q: Quantity) -> None:
        self.entries[name] = q

    def table(self) -> List[dict]:
        return [{"field": k, "value": q.value, "eff_std": q.effective_std(),
                 "tier": q.tier.name, "source": q.source}
                for k, q in self.entries.items()]

    def mc_distributions(self, fields: List[str]) -> Dict[str, tuple]:
        """Build the `uncertain` dict consumed by propagate_mc directly from the
        registry. Cost-like positive quantities (ESTIMATED tier) get a lognormal
        (no negative draws, right-skew); everything else a normal at the
        tier-floored std. This is where provenance becomes uncertainty."""
        dists: Dict[str, tuple] = {}
        for name in fields:
            if name not in self.entries or name in _SCALAR_ONLY:
                continue
            q = self.entries[name]
            sd = q.effective_std()
            if q.tier == DataTier.ESTIMATED and q.value > 0:
                # convert absolute std -> geometric std for a lognormal centred on value
                gstd = float(max(1.05, 1.0 + sd / abs(q.value)))
                dists[name] = ("lognormal", q.value, gstd)
            else:
                dists[name] = ("normal", q.value, sd)
        return dists


def _as_quantity(name: str, raw, unit: str = "") -> Tuple[float, Quantity]:
    """Accept a scalar or a {value,std,tier,source} dict; return (value, Quantity)."""
    if isinstance(raw, dict):
        tier = raw.get("tier", "ESTIMATED")
        tier = DataTier[tier] if isinstance(tier, str) else DataTier(tier)
        q = Quantity(value=float(raw["value"]), std=float(raw.get("std", 0.0)),
                     tier=tier, unit=raw.get("unit", unit),
                     source=raw.get("source", ""), note=raw.get("note", ""))
        return q.value, q
    return float(raw), Quantity(value=float(raw), std=0.0,
                                tier=DataTier.ESTIMATED, unit=unit,
                                source="literal-in-config")


class ScenarioError(ValueError):
    """A scenario file that cannot be turned into a Scenario. The message is
    written for the person who made the file, not for a developer."""


def load_scenario(path: str) -> Tuple[Scenario, ProvenanceRegistry]:
    """Load a Scenario + ProvenanceRegistry from a YAML file."""
    with open(path, "r") as fh:
        return load_scenario_text(fh.read())


def load_scenario_text(text: str):
    """Load a Scenario + ProvenanceRegistry from YAML text.

    Raises ScenarioError naming the offending field when the file is not a
    mapping, has an unknown or missing field, an unknown tier, or a value that
    is not a number. Nothing is defaulted: an incomplete scenario is rejected
    rather than silently completed.
    """
    try:
        cfg = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ScenarioError(f"not valid YAML: {exc}") from exc
    if not isinstance(cfg, dict):
        raise ScenarioError("a scenario must be a YAML mapping of "
                            "`field: value` lines; this file is not.")
    cfg = dict(cfg)

    reg = ProvenanceRegistry()
    kwargs: Dict[str, float] = {}

    # 1) reaction stoichiometry (non-empirical) -------------------------------
    rxn_key = cfg.pop("reaction", None)
    cls = Scenario
    route = None
    if rxn_key is not None:
        try:
            route = get_route(rxn_key)
        except KeyError:
            route = None
    if route is not None and route.kind == THERMAL:
        cls = ThermalScenario
        r = route.reaction
        kwargs.update(molar_mass_prod=r.molar_mass_prod, m_co2=r.kg_co2_per_kg_prod,
                      m_h2=r.kg_h2_per_kg_prod, h2_per_carbon=route.h2_per_carbon)
    elif rxn_key is not None:
        key = str(rxn_key).strip().lower()
        rxn = _REACTION_ALIASES.get(key)
        if rxn is None:  # fall back to substring match against canonical names
            rxn = next((r for k, r in REACTIONS.items() if key in k.lower()), None)
        if rxn is None:
            raise ScenarioError(f"Unknown reaction '{rxn_key}'. "
                                f"Known: {sorted(set(_REACTION_ALIASES) | set(ROUTES))}")
        kwargs.update(n_electrons=rxn.n_electrons,
                      molar_mass_prod=rxn.molar_mass_prod,
                      m_co2=rxn.kg_co2_per_kg_prod)

    # 2) remaining fields ------------------------------------------------------
    known = {f.name for f in dataclasses.fields(cls)}
    unknown = sorted(set(map(str, cfg)) - known)
    if unknown:
        raise ScenarioError(f"unknown field(s): {', '.join(unknown)}. "
                            f"Allowed: reaction, {', '.join(sorted(known))}")
    for name, raw in cfg.items():
        if name in _REACTION_DERIVED | _THERMAL_DERIVED and name in kwargs:
            continue  # already set by the reaction
        try:
            value, q = _as_quantity(name, raw)
        except KeyError as exc:
            raise ScenarioError(
                f"{name}: {exc.args[0]!r} is missing or not recognised. A tagged "
                f"field needs `value` and a tier in "
                f"{[t.name for t in DataTier]}.") from exc
        except (TypeError, ValueError) as exc:
            raise ScenarioError(f"{name}: could not read {raw!r} as a number "
                                f"({exc})") from exc
        kwargs[name] = value
        reg.add(name, q)

    required = {f.name for f in dataclasses.fields(cls)
                if f.default is dataclasses.MISSING}
    missing = sorted(required - set(kwargs))
    if missing:
        raise ScenarioError(
            f"missing required field(s): {', '.join(missing)}. A scenario file "
            f"must be complete; nothing is defaulted silently."
            + ("" if rxn_key is not None else
               " (`reaction: co|formate|methanol` sets n_electrons, "
               "molar_mass_prod and m_co2; `reaction: methanol_thermal` "
               "selects the thermal hydrogenation model.)"))
    return cls(**kwargs), reg
