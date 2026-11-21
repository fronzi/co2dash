"""
Decision layer: one scenario -> one auditable assessment.

Everything the interface shows about a scenario is assembled here, as plain
data, so that (a) the verdict has a single definition instead of one per screen,
(b) the same numbers reach the screen, the comparison table and the exported
report, and (c) it can be unit-tested without a browser.

Nothing in this module introduces a new empirical constant. Every quantity is an
algebraic consequence of the Scenario fields and of techno_economic.py:

    cost_breakdown   the terms of the LCOP sum, separately
    breakevens       closed-form solutions of net = 0 and MAC = carbon price
    plant_scale      per-kg results multiplied by the declared annual production
    lever_targets    1-D search for the value of each lever that reaches viability
    assess           the above + Monte-Carlo verdict, in one record

UNITS. Costs in USD, masses in kg unless a key says tonnes, energy in kWh,
grid intensity in kg CO2 per kWh, MAC in USD per kg CO2 (keys ending `_per_t`
are USD per tonne).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

import numpy as np

from .techno_economic import (Scenario, capital_recovery_factor,  # noqa: F401
                              specific_electricity_kwh_per_kg)
from .uncertainty import propagate_mc

# --------------------------------------------------------------------- verdict
FEASIBLE = "Feasible"
MARGINAL = "Marginal"
NOT_FEASIBLE = "Not feasible at this price"
NOT_CLIMATE_POSITIVE = "Not climate-positive"
VERDICTS = (FEASIBLE, MARGINAL, NOT_FEASIBLE, NOT_CLIMATE_POSITIVE)

# Decision thresholds on the Monte-Carlo probabilities. These are CONVENTIONS of
# this tool, not statistical results: they say how much probability mass the
# words stand for. They are exported with every report so a reader can re-label.
P_NET_GATE = 0.5          # below: more likely than not to emit more than it stores
P_FEASIBLE = 0.5          # at or above: more likely than not cheaper than the price
P_MARGINAL = 0.15         # at or above (and below P_FEASIBLE): a real but minority chance


def classify(p_net_positive: float, p_feasible: float) -> str:
    """Map the two Monte-Carlo probabilities to a verdict label.

    The climate gate comes first: a route that is more likely than not to emit
    more CO2 than it stores has no meaningful abatement cost, whatever its MAC
    draws look like.
    """
    if p_net_positive < P_NET_GATE:
        return NOT_CLIMATE_POSITIVE
    if p_feasible >= P_FEASIBLE:
        return FEASIBLE
    if p_feasible >= P_MARGINAL:
        return MARGINAL
    return NOT_FEASIBLE


# ---------------------------------------------------------------- distributions
UNCERTAIN_FIELDS = ("faradaic_efficiency", "cell_voltage", "c_elec",
                    "capex_total", "grid_intensity", "lcop_conventional")
THERMAL_UNCERTAIN_FIELDS = ("co2_conversion", "selectivity", "space_time_yield",
                            "h2_elec_kwh_per_kg", "c_h2", "c_elec", "capex_total",
                            "grid_intensity", "lcop_conventional")


def route_of(base) -> str:
    """'electrochemical' or 'thermal': which process model a scenario uses."""
    return getattr(base, "ROUTE", "electrochemical")


def uncertain_fields(base) -> tuple:
    return THERMAL_UNCERTAIN_FIELDS if route_of(base) == "thermal" else UNCERTAIN_FIELDS


def _thermal_distributions(base) -> Dict[str, tuple]:
    """Generic what-if spreads for a thermal scenario. MODELLING CHOICES, not
    measured uncertainties: per-pass conversion +/-0.03 and selectivity +/-0.05
    (normal, absolute), space-time yield lognormal with geometric sd 1.3,
    electricity price, H2 price and CAPEX lognormal with geometric sd 1.4, 1.4
    and 1.5, electrolysis electricity +/-5 % (normal), grid intensity +/-0.03
    kg/kWh (uniform). A term that is zero (H2 not purchased, or not made on
    site) is not sampled."""
    d = {
        "co2_conversion": ("normal", base.co2_conversion, 0.03),
        "selectivity": ("normal", base.selectivity, 0.05),
        "space_time_yield": ("lognormal", base.space_time_yield, 1.3),
        "c_elec": ("lognormal", base.c_elec, 1.4),
        "capex_total": ("lognormal", base.capex_total, 1.5),
        "grid_intensity": ("uniform", max(0.0, base.grid_intensity - 0.03),
                           base.grid_intensity + 0.03),
    }
    if base.c_h2 > 0:
        d["c_h2"] = ("lognormal", base.c_h2, 1.4)
    if base.h2_elec_kwh_per_kg > 0:
        d["h2_elec_kwh_per_kg"] = ("normal", base.h2_elec_kwh_per_kg,
                                   0.05 * base.h2_elec_kwh_per_kg)
    return d


def generic_distributions(base: Scenario) -> Dict[str, tuple]:
    """Input distributions used when no tier-tagged scenario is loaded.

    These spreads are MODELLING CHOICES for what-if exploration, not measured
    uncertainties: FE +/-0.10 and V +/-0.3 V (normal), electricity price and
    CAPEX lognormal with geometric sd 1.4 and 1.5, grid intensity +/-0.03
    kg/kWh (uniform). A loaded scenario replaces them with tier-derived ones.
    A thermal scenario has its own set: see `_thermal_distributions`.
    """
    if route_of(base) == "thermal":
        return _thermal_distributions(base)
    return {
        "faradaic_efficiency": ("normal", base.faradaic_efficiency, 0.10),
        "cell_voltage": ("normal", base.cell_voltage, 0.3),
        "c_elec": ("lognormal", base.c_elec, 1.4),
        "capex_total": ("lognormal", base.capex_total, 1.5),
        "grid_intensity": ("uniform", max(0.0, base.grid_intensity - 0.03),
                           base.grid_intensity + 0.03),
    }


def distributions_for(base: Scenario, registry=None) -> Dict[str, tuple]:
    """The one place that decides which distributions drive the Monte-Carlo.

    With a ProvenanceRegistry the spreads come from the data tiers and are
    re-centred on `base`, so a field overridden after loading (grid region,
    DFT-derived voltage) is sampled around its current value. Without one, the
    generic what-if spreads are used.
    """
    if registry is None:
        return generic_distributions(base)
    from .recommend import _recenter
    return _recenter(registry.mc_distributions(list(uncertain_fields(base))), base)


# ------------------------------------------------------------- deterministic
def cost_breakdown(s: Scenario) -> Dict[str, float]:
    """The terms of the LCOP sum, USD per kg of product. They add up to LCOP."""
    if hasattr(s, "cost_terms"):            # a route with its own model
        return s.cost_terms()
    e_elec = float(specific_electricity_kwh_per_kg(
        s.n_electrons, s.cell_voltage, s.molar_mass_prod,
        s.faradaic_efficiency, s.rectifier_eff))
    crf = capital_recovery_factor(s.disc_rate, s.lifetime_yr)
    return {
        "capital": s.capex_total * crf / s.annual_production_kg,
        "fixed_om": s.opex_fix_per_yr / s.annual_production_kg,
        "co2_feed": s.c_co2 * s.m_co2,
        "electricity": s.c_elec * e_elec,
        "hydrogen": s.c_h2 * s.m_h2,
    }


def breakevens(s: Scenario, carbon_price_usd_per_kg: float) -> Dict[str, Optional[float]]:
    """Closed-form thresholds. None means 'does not exist for this scenario'.

    grid_intensity      I* with net abatement = 0
    c_elec_for_carbon_price   electricity price at which MAC = carbon price
    c_elec_for_parity   electricity price at which LCOP = conventional price
    carbon_price        the carbon price that makes the route break even (= MAC)
    green_premium       LCOP - conventional price (USD/kg) and as a fraction

    The two electricity-price thresholds need net abatement > 0 (the first one)
    and can come out negative, which means no electricity price reaches the
    target with the other inputs as they are; that case is returned as None.
    """
    ev = s.evaluate()
    e_elec = ev["e_elec_kwh_per_kg"]
    net = ev["net_abatement_kg_per_kg"]
    parts = cost_breakdown(s)
    non_elec = sum(v for k, v in parts.items() if k != "electricity")

    istar = ev["breakeven_grid_intensity"]
    out: Dict[str, Optional[float]] = {
        "grid_intensity": float(istar) if np.isfinite(istar) and istar > 0 else None,
        "carbon_price": float(ev["mac_usd_per_kg_co2"]) if net > 0 else None,
        "green_premium": float(ev["lcop_usd_per_kg"] - s.lcop_conventional),
        "green_premium_fraction": (float(ev["lcop_usd_per_kg"] / s.lcop_conventional - 1.0)
                                   if s.lcop_conventional > 0 else None),
        "c_elec_for_carbon_price": None,
        "c_elec_for_parity": None,
    }
    if e_elec > 0:
        parity = (s.lcop_conventional - non_elec) / e_elec
        out["c_elec_for_parity"] = float(parity) if parity > 0 else None
        if net > 0:
            c = (carbon_price_usd_per_kg * net + s.lcop_conventional - non_elec) / e_elec
            out["c_elec_for_carbon_price"] = float(c) if c > 0 else None
    return out


def plant_scale(s: Scenario) -> Dict[str, float]:
    """Per-kg results at the declared annual production.

    `mean_power_MW` is annual electricity divided by 8760 h: an annual average,
    not a nameplate rating (which depends on the capacity factor, not modelled).
    """
    ev = s.evaluate()
    q = s.annual_production_kg
    elec_kwh = ev["e_elec_kwh_per_kg"] * q
    return {
        "product_t_per_yr": q / 1e3,
        "co2_feed_t_per_yr": (s.co2_feed_per_kg() if hasattr(s, "co2_feed_per_kg")
                              else s.m_co2) * q / 1e3,
        "net_abatement_t_per_yr": ev["net_abatement_kg_per_kg"] * q / 1e3,
        "electricity_GWh_per_yr": elec_kwh / 1e6,
        "mean_power_MW": elec_kwh / 8760.0 / 1e3,
        "cost_premium_usd_per_yr": (ev["lcop_usd_per_kg"] - s.lcop_conventional) * q,
    }


@dataclass
class LeverTarget:
    field: str
    label: str
    current: float
    target: Optional[float]      # None: this lever alone does not reach viability
    reachable: bool
    already_viable: bool = False


def lever_targets(s: Scenario, carbon_price_usd_per_kg: float) -> List[LeverTarget]:
    """For each controllable lever, the value it must reach — moved ALONE, all
    other inputs fixed at their nominal values — for the route to be
    climate-positive with MAC below the carbon price.

    Deterministic (nominal inputs, no Monte-Carlo): a target is where the
    central estimate crosses the boundary, i.e. roughly a 50% chance, not a
    guarantee. Searched on a 60-point sweep, so quoted to that resolution.
    """
    from .recommend import _LEVERS, _LABEL, _target_value
    ev = s.evaluate()
    viable_now = bool(ev["net_abatement_kg_per_kg"] > 0
                      and ev["mac_usd_per_kg_co2"] < carbon_price_usd_per_kg)
    out = []
    for f in _LEVERS:
        if not hasattr(s, f):               # lever of another route
            continue
        val, ok = _target_value(s, f, carbon_price_usd_per_kg)
        out.append(LeverTarget(field=f, label=_LABEL.get(f, f),
                               current=float(getattr(s, f)),
                               target=val, reachable=ok,
                               already_viable=viable_now))
    return out


# ------------------------------------------------------------------ assessment
@dataclass
class Assessment:
    """Everything shown about one scenario. `mc_samples` holds the raw draws for
    plotting and is excluded from `to_dict()`."""
    label: str
    verdict: str
    carbon_price_usd_per_kg: float
    kpis: Dict[str, float]
    costs: Dict[str, float]
    breakevens: Dict[str, Optional[float]]
    plant: Dict[str, float]
    targets: List[LeverTarget]
    p_net_positive: float
    p_feasible: float
    mac_median_per_t: float          # over FINITE draws only; see nonfinite_fraction
    mac_p05_per_t: float
    mac_p95_per_t: float
    nonfinite_fraction: float        # share of draws with net abatement <= 0
    distributions: Dict[str, tuple]
    distribution_basis: str          # 'data tiers' | 'generic what-if spreads'
    n_mc: int
    seed: int
    mc_samples: Dict[str, np.ndarray] = field(default_factory=dict, repr=False)

    def to_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k not in ("mc_samples", "targets")}
        d["targets"] = [asdict(t) for t in self.targets]
        d["distributions"] = {k: list(v) for k, v in self.distributions.items()}
        d["thresholds"] = {"p_net_gate": P_NET_GATE, "p_feasible": P_FEASIBLE,
                           "p_marginal": P_MARGINAL}
        return _jsonable(d)


def _jsonable(x):
    """Strict-JSON-safe copy: numpy scalars to Python, non-finite floats to the
    strings 'inf' / '-inf' / 'nan' (JSON has no literal for them)."""
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        x = float(x)
        if np.isnan(x):
            return "nan"
        if np.isinf(x):
            return "inf" if x > 0 else "-inf"
        return x
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def assess(base: Scenario, carbon_price_usd_per_kg: float, registry=None,
           label: str = "", n_mc: int = 40_000, seed: int = 0,
           distributions: Optional[Dict[str, tuple]] = None) -> Assessment:
    """Evaluate a scenario: nominal KPIs, Monte-Carlo verdict, break-evens,
    plant-scale totals and single-lever targets."""
    dists = distributions if distributions is not None else distributions_for(base, registry)
    mc = propagate_mc(base, dists, carbon_price_usd_per_kg, n=n_mc, seed=seed)
    ev = base.evaluate()
    mac = mc["mac"]
    return Assessment(
        label=label,
        verdict=classify(mc["p_net_positive"], mc["p_mac_below_carbon_price"]),
        carbon_price_usd_per_kg=float(carbon_price_usd_per_kg),
        kpis={k: float(v) for k, v in ev.items()},
        costs=cost_breakdown(base),
        breakevens=breakevens(base, carbon_price_usd_per_kg),
        plant=plant_scale(base),
        targets=lever_targets(base, carbon_price_usd_per_kg),
        p_net_positive=mc["p_net_positive"],
        p_feasible=mc["p_mac_below_carbon_price"],
        mac_median_per_t=mc["mac_median"] * 1000.0,
        mac_p05_per_t=mc["mac_p05"] * 1000.0,
        mac_p95_per_t=mc["mac_p95"] * 1000.0,
        nonfinite_fraction=float(1.0 - np.isfinite(mac).mean()),
        distributions=dists,
        distribution_basis="data tiers" if registry is not None and distributions is None
        else "generic what-if spreads" if distributions is None else "caller-supplied",
        n_mc=int(n_mc), seed=int(seed),
        mc_samples={"mac": mac, "net_abatement": mc["net_abatement"], "lcop": mc["lcop"]})
