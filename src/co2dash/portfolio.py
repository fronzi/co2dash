"""
Portfolio layer: put several options side by side under ONE carbon price.

Two uses:
  compare        named scenarios (saved what-ifs, loaded files, measured rows)
  region_sweep   one scenario evaluated on each sourced grid profile

Both return plain rows (list of dicts) with units in the keys, ready for a table
or a CSV export. Ordering is by the decision, not by a single cost number:
verdict class first, then P(MAC < carbon price), then P(net > 0).
"""
from __future__ import annotations

import dataclasses
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .decision import Assessment, VERDICTS, assess
from .energy import COUNTRY_PROFILES
from .techno_economic import Scenario

_VERDICT_ORDER = {v: i for i, v in enumerate(VERDICTS)}


def assessment_row(a: Assessment, base: Scenario) -> Dict[str, object]:
    """One comparison-table row for an assessed scenario."""
    k = a.kpis
    mac = k["mac_usd_per_tonne_co2"]
    if getattr(base, "ROUTE", "") == "thermal":
        perf = {"conversion per pass": round(base.co2_conversion, 3),
                "selectivity": round(base.selectivity, 3),
                "overall yield": round(k["overall_yield"], 3),
                "H2 feed (kg/kg)": round(k["h2_feed_kg_per_kg"], 4)}
    else:
        perf = {"FE": round(base.faradaic_efficiency, 3),
                "cell voltage (V)": round(base.cell_voltage, 2)}
    return {
        "option": a.label,
        "verdict": a.verdict,
        "P(net > 0)": round(a.p_net_positive, 3),
        "P(MAC < price)": round(a.p_feasible, 3),
        "MAC median ($/t CO2)": _finite(a.mac_median_per_t),
        "MAC nominal ($/t CO2)": _finite(mac),
        "LCOP ($/kg)": round(k["lcop_usd_per_kg"], 3),
        "net abatement (kg CO2/kg)": round(k["net_abatement_kg_per_kg"], 3),
        "energy (kWh/kg)": round(k["e_elec_kwh_per_kg"], 2),
        "net abatement (t CO2/yr)": round(a.plant["net_abatement_t_per_yr"], 0),
        **perf,
        "electricity ($/kWh)": round(base.c_elec, 4),
        "grid (kg CO2/kWh)": round(base.grid_intensity, 4),
        "uncertainty basis": a.distribution_basis,
    }


def _finite(x: float) -> Optional[float]:
    """None for a non-finite MAC (net abatement <= 0): shown as blank, never as 0."""
    return round(float(x), 0) if np.isfinite(x) else None


def rank_rows(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    return sorted(rows, key=lambda r: (_VERDICT_ORDER.get(str(r["verdict"]), 99),
                                       -float(r["P(MAC < price)"]),
                                       -float(r["P(net > 0)"])))


def compare(options: Sequence[Tuple[str, Scenario, object]],
            carbon_price_usd_per_kg: float, n_mc: int = 20_000,
            seed: int = 0) -> List[Dict[str, object]]:
    """Assess several (label, Scenario, registry-or-None) options and rank them.

    Every option is judged against the same carbon price and the same seed. The
    uncertainty basis can differ between options (tier-derived for a loaded
    file, generic spreads otherwise) and is reported per row, because comparing
    a probability built on data tiers with one built on generic spreads is only
    indicative.
    """
    rows = []
    for label, scen, reg in options:
        a = assess(scen, carbon_price_usd_per_kg, registry=reg, label=label,
                   n_mc=n_mc, seed=seed)
        rows.append(assessment_row(a, scen))
    return rank_rows(rows)


def region_sweep(base: Scenario, carbon_price_usd_per_kg: float, registry=None,
                 n_mc: int = 20_000, seed: int = 0) -> List[Dict[str, object]]:
    """Evaluate `base` on every sourced grid profile.

    ONLY the grid carbon intensity changes between rows. The static profiles
    carry no electricity price, so the scenario's own price is used everywhere;
    a row therefore answers 'is this route climate-positive on that grid, at my
    assumed electricity price?', not 'what would it cost there'.

    The grid intensity is sampled from each profile's own sourced uncertainty
    (normal, tier-floored), replacing the scenario's grid distribution.
    """
    from .decision import distributions_for
    rows = []
    for code, prof in COUNTRY_PROFILES.items():
        q = prof.grid_intensity
        scen = dataclasses.replace(base, grid_intensity=q.value)
        dists = dict(distributions_for(scen, registry))
        dists["grid_intensity"] = ("normal", q.value, q.effective_std())
        a = assess(scen, carbon_price_usd_per_kg, label=prof.name, n_mc=n_mc,
                   seed=seed, distributions=dists)
        be = a.breakevens["grid_intensity"]
        rows.append({
            "region": prof.name,
            "grid (kg CO2/kWh)": round(q.value, 3),
            "verdict": a.verdict,
            "P(net > 0)": round(a.p_net_positive, 3),
            "P(MAC < price)": round(a.p_feasible, 3),
            "net abatement (kg CO2/kg)": round(a.kpis["net_abatement_kg_per_kg"], 3),
            "MAC median ($/t CO2)": _finite(a.mac_median_per_t),
            "headroom to break-even grid (kg CO2/kWh)":
                round(be - q.value, 3) if be is not None else None,
            "grid source": q.source,
        })
    return rank_rows(rows)
