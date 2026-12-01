"""Catalyst headroom: the ideal-catalyst bound and the decision it supports."""
import dataclasses
import os

import pytest

from co2dash.config import load_scenario_text
from co2dash.decision import assess
from co2dash.headroom import (COULD_DECIDE, FIXED_BY_IDEAL, NOT_DECISIVE, ONLY_WITH_CAPEX,
                              catalyst_headroom, headroom_markdown, ideal_catalyst)
from co2dash.validation_thermal import jrc_scenario
from conftest import REPO_ROOT


def _example(tag):
    path = os.path.join(REPO_ROOT, "examples", f"example_SCENARIO_thermal_{tag}.yaml")
    with open(path) as fh:
        return load_scenario_text(fh.read())


def test_ideal_catalyst_removes_recycle_purge_loss_and_catalyst_cost():
    ev = ideal_catalyst(jrc_scenario()).evaluate()
    assert ev["overall_yield"] == pytest.approx(1.0)
    assert ev["recycle_mol_per_mol_product"] == pytest.approx(0.0, abs=1e-12)
    assert ideal_catalyst(jrc_scenario()).cost_terms()["catalyst"] == 0.0


def test_the_bound_is_never_worse_than_the_scenario():
    """Monotonicity the module relies on: nothing about the ideal catalyst can
    raise the cost or lower the net abatement."""
    base = jrc_scenario()
    for x, s in ((0.05, 0.5), (0.22, 0.95), (0.6, 0.99)):
        sc = dataclasses.replace(base, co2_conversion=x, selectivity=s)
        a, b = sc.evaluate(), ideal_catalyst(sc).evaluate()
        assert b["lcop_usd_per_kg"] <= a["lcop_usd_per_kg"] + 1e-12
        assert b["net_abatement_kg_per_kg"] >= a["net_abatement_kg_per_kg"] - 1e-12


def test_bound_cases_do_not_sample_what_the_bound_fixes():
    base, reg = _example("B_wind_published-price")
    a = assess(base, 0.3, registry=reg, n_mc=4000)
    h = catalyst_headroom(base, 0.3, current=a, n_mc=4000, seed=a.seed,
                          distributions=a.distributions)
    assert h.cases[0].verdict == a.verdict          # the scenario row is the scenario
    assert set(FIXED_BY_IDEAL) & set(a.distributions)   # the scenario does sample them


@pytest.mark.parametrize("tag, price, outcome", [
    ("A_EU-grid", 0.3, NOT_DECISIVE),               # climate gate: energy decides
    ("A_EU-grid", 1.0, NOT_DECISIVE),
    ("B_wind_published-price", 0.3, ONLY_WITH_CAPEX),
    ("C_wind_HYPOTHETICAL-cheap-power", 0.3, NOT_DECISIVE),   # already feasible
])
def test_outcomes_on_the_example_scenarios(tag, price, outcome):
    base, reg = _example(tag)
    h = catalyst_headroom(base, price, registry=reg, n_mc=10_000)
    assert h.applicable and h.outcome == outcome, (h.outcome, [c.verdict for c in h.cases])


def test_a_poor_catalyst_in_a_favourable_context_is_worth_working_on():
    base, _ = _example("C_wind_HYPOTHETICAL-cheap-power")
    poor = dataclasses.replace(base, co2_conversion=0.03, selectivity=0.4,
                               space_time_yield=0.2)
    h = catalyst_headroom(poor, 0.3, n_mc=10_000)
    assert h.outcome == COULD_DECIDE
    conv = next(t for t in h.catalyst_targets if t["field"] == "co2_conversion")
    assert conv["reachable"] and 0.03 < conv["target"] < 1.0
    assert "Is catalyst work worth it here?" in headroom_markdown(h, 300)


def test_electrolysis_is_declared_out_of_scope():
    from co2dash import Scenario
    from co2dash.config import load_scenario
    s, _ = load_scenario(os.path.join(REPO_ROOT, "examples", "example_SCENARIO_CO2-to-CO.yaml"))
    assert isinstance(s, Scenario)
    h = catalyst_headroom(s, 0.3, n_mc=2000)
    assert not h.applicable and "thermal route only" in h.reason


@pytest.mark.parametrize("key", ["methane_thermal", "co_thermal"])
def test_equilibrium_limit_for_other_routes(key):
    from co2dash.headroom import equilibrium_limit
    from co2dash.reactions import get_route
    rt = get_route(key)
    s = dataclasses.replace(jrc_scenario(), molar_mass_prod=rt.reaction.molar_mass_prod,
                            m_co2=rt.reaction.kg_co2_per_kg_prod,
                            m_h2=rt.reaction.kg_h2_per_kg_prod,
                            h2_per_carbon=rt.h2_per_carbon,
                            reactor_temperature_k=573.0 if key == "methane_thermal" else 1073.0)
    lim = equilibrium_limit(s)
    assert lim["available"] and 0 < lim["x_max"] <= 1
