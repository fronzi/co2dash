"""
Catalyst headroom: can ANY catalyst change the decision in this context?

The question a researcher asks before spending on catalyst experiments or
calculations is not "how good is my oxide" but "if my oxide were as good as a
catalyst can be, would the decision change, given the energy prices, carbon
intensities and carbon price I am working with?". This module answers that,
for the thermal route, with the scenario the user built and nothing else.

THE BOUND
    The ideal catalyst is the scenario with
        co2_conversion = 1, selectivity = 1    -> carbon per pass 1: no recycle,
                                                  no loss to purge (yield 1)
        c_catalyst     = 0                     -> no catalyst cost
    and everything else unchanged. It is an upper bound on what a catalyst can
    do INSIDE THIS MODEL, not an achievable catalyst: chemical equilibrium caps
    the per-pass conversion at plant conditions, and nothing here computes that
    cap. Consequences:
      * "the ideal catalyst does not change the verdict" is robust: no real
        catalyst can do better than the bound;
      * "the ideal catalyst changes the verdict" is NOT evidence that a real one
        will: it says the catalyst is worth looking at, and the lever targets
        then say how far it must go. Whether that is reachable needs an
        equilibrium calculation and data.

WHAT THE MODEL LEAVES OUT (it biases the bound DOWN, i.e. against the catalyst)
    The investment is a fixed input. In a real plant a better catalyst shrinks
    the reactor and the recycle loop, so it also lowers the investment. The
    'outer bound' row therefore repeats the ideal case with NO capital cost at
    all: no catalyst-driven saving can exceed that. A verdict that the outer
    bound does not change is not changed by any capital saving either.

UNCERTAINTY
    The ideal and outer cases are assessed with the same input distributions as
    the scenario, minus the ones the bound fixes (conversion, selectivity,
    space-time yield; and the investment for the outer bound). The
    probabilities therefore move only because the catalyst moved.

Nothing here is empirical. No value is introduced beyond 1, 1 and 0 above.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .decision import (VERDICTS, Assessment, assess, breakevens, distributions_for,
                       lever_targets, route_of)

IDEAL = {"co2_conversion": 1.0, "selectivity": 1.0, "c_catalyst": 0.0}
FIXED_BY_IDEAL = ("co2_conversion", "selectivity", "space_time_yield")
CATALYST_LEVERS = ("co2_conversion", "selectivity", "space_time_yield",
                   "catalyst_lifetime_h")

NOT_DECISIVE = "not decisive"          # even the bound leaves the verdict unchanged
COULD_DECIDE = "could decide"          # the bound improves the verdict
ONLY_WITH_CAPEX = "only with capital"  # only the outer bound improves the verdict

ASSUMPTIONS = (
    "Ideal catalyst: per-pass CO₂ conversion 1, selectivity 1, no catalyst cost; "
    "every other input as in the scenario.",
    "It is a bound, not a catalyst: chemical equilibrium limits the per-pass "
    "conversion and is not computed here.",
    "The investment does not depend on the catalyst in this model. The outer "
    "bound sets it to zero to cover any catalyst-driven saving.",
    "Uncertainty: the scenario's own input distributions, without those the "
    "bound fixes.",
)


@dataclass
class Case:
    name: str
    verdict: str
    p_net_positive: float
    p_feasible: float
    mac_median_per_t: float
    lcop_usd_per_kg: float
    net_abatement_kg_per_kg: float
    e_elec_kwh_per_kg: float
    costs: Dict[str, float]
    breakeven_grid_intensity: Optional[float]
    c_elec_for_carbon_price: Optional[float]


@dataclass
class Headroom:
    applicable: bool
    reason: str = ""
    outcome: str = ""
    message: str = ""
    cases: List[Case] = field(default_factory=list)
    catalyst_targets: List[dict] = field(default_factory=list)
    other_targets: List[dict] = field(default_factory=list)
    assumptions: tuple = ASSUMPTIONS

    def case(self, name: str) -> Case:
        return next(c for c in self.cases if c.name == name)

    def to_dict(self) -> dict:
        from .decision import _jsonable
        return _jsonable(dataclasses.asdict(self))


def ideal_catalyst(s):
    """The scenario with the ideal catalyst (see module docstring)."""
    return dataclasses.replace(s, **IDEAL)


def _rank(verdict: str) -> int:
    """0 is best (Feasible), 3 is worst (Not climate-positive)."""
    return VERDICTS.index(verdict)


def _case(name: str, s, a: Assessment, carbon_price: float) -> Case:
    be = breakevens(s, carbon_price)
    return Case(name=name, verdict=a.verdict, p_net_positive=a.p_net_positive,
                p_feasible=a.p_feasible, mac_median_per_t=a.mac_median_per_t,
                lcop_usd_per_kg=a.kpis["lcop_usd_per_kg"],
                net_abatement_kg_per_kg=a.kpis["net_abatement_kg_per_kg"],
                e_elec_kwh_per_kg=a.kpis["e_elec_kwh_per_kg"], costs=a.costs,
                breakeven_grid_intensity=be["grid_intensity"],
                c_elec_for_carbon_price=be["c_elec_for_carbon_price"])


def catalyst_headroom(base, carbon_price_usd_per_kg: float, registry=None,
                      current: Optional[Assessment] = None, n_mc: int = 20_000,
                      seed: int = 0, distributions: Optional[dict] = None) -> Headroom:
    """Compare the scenario with the ideal-catalyst bound and the outer bound.

    `current` may be the scenario's existing assessment (pass its n_mc, seed
    and distributions); it is recomputed otherwise, so that all three cases
    share their draws.
    """
    if route_of(base) != "thermal":
        return Headroom(False, reason=(
            "Available for the thermal route only. For electrolysis the "
            "catalyst also sets the cell voltage, whose lower bound needs a "
            "thermodynamic reference this tool does not yet hold."))
    dists = distributions if distributions is not None else distributions_for(base, registry)
    if (current is None or current.n_mc != n_mc or current.seed != seed
            or current.distributions != dists):
        current = assess(base, carbon_price_usd_per_kg, distributions=dists,
                         n_mc=n_mc, seed=seed)
    ideal = ideal_catalyst(base)
    d_ideal = {k: v for k, v in dists.items() if k not in FIXED_BY_IDEAL}
    a_ideal = assess(ideal, carbon_price_usd_per_kg, distributions=d_ideal,
                     n_mc=n_mc, seed=seed)
    outer = dataclasses.replace(ideal, capex_total=0.0)
    d_outer = {k: v for k, v in d_ideal.items() if k != "capex_total"}
    a_outer = assess(outer, carbon_price_usd_per_kg, distributions=d_outer,
                     n_mc=n_mc, seed=seed)
    cases = [_case("scenario", base, current, carbon_price_usd_per_kg),
             _case("ideal catalyst", ideal, a_ideal, carbon_price_usd_per_kg),
             _case("ideal catalyst, no capital cost", outer, a_outer,
                   carbon_price_usd_per_kg)]

    r0, r1, r2 = (_rank(c.verdict) for c in cases)
    if r1 < r0:
        outcome = COULD_DECIDE
        msg = (f"A better catalyst could change the decision: with the ideal "
               f"catalyst the verdict moves from *{cases[0].verdict}* to "
               f"*{cases[1].verdict}*. This is a bound; check how far a real "
               f"catalyst must go (targets below) and whether equilibrium "
               f"allows it before committing to experiments.")
    elif r2 < r0:
        outcome = ONLY_WITH_CAPEX
        msg = (f"The catalyst alone does not change the decision: the ideal "
               f"catalyst leaves it at *{cases[1].verdict}*. Only if a better "
               f"catalyst also removed the whole investment would it move to "
               f"*{cases[2].verdict}*. Catalyst work is hard to justify on "
               f"these economics unless it cuts the plant cost substantially.")
    else:
        outcome = NOT_DECISIVE
        msg = (f"No catalyst can change the decision in this context: even the "
               f"ideal catalyst, with no investment at all, leaves it at "
               f"*{cases[2].verdict}*. What decides is listed below.")
        if r0 == 0:
            msg = ("The route is already feasible here, and remains so with any "
                   "catalyst. A better catalyst only widens the margin "
                   f"(abatement cost {cases[0].mac_median_per_t:,.0f} → "
                   f"{cases[1].mac_median_per_t:,.0f} per t).")

    tg = [dataclasses.asdict(t) for t in lever_targets(base, carbon_price_usd_per_kg)]
    cat = [t for t in tg if t["field"] in CATALYST_LEVERS]
    other = [t for t in tg if t["field"] not in CATALYST_LEVERS]
    return Headroom(True, outcome=outcome, message=msg, cases=cases,
                    catalyst_targets=cat, other_targets=other)


def headroom_markdown(h: Headroom, carbon_price_usd_per_t: float) -> str:
    """The panel as a section of the decision brief."""
    if not h.applicable:
        return f"## Is catalyst work worth it here?\n\n{h.reason}\n"
    rows = "\n".join(
        f"| {c.name} | {c.verdict} | {c.p_net_positive:.0%} | {c.p_feasible:.0%} | "
        f"{c.lcop_usd_per_kg:.3f} | {c.net_abatement_kg_per_kg:+.2f} |" for c in h.cases)
    msg = h.message.replace("*", "")
    out = (f"## Is catalyst work worth it here?\n\n{msg}\n\n"
           f"| case | verdict | P(net abatement > 0) | P(MAC < {carbon_price_usd_per_t:,.0f}/t) "
           f"| cost per kg | net abatement (kg CO2/kg) |\n|---|---|---|---|---|---|\n{rows}\n\n"
           "How the bound is built:\n\n" + "\n".join(f"- {s}" for s in h.assumptions) + "\n")
    return out
