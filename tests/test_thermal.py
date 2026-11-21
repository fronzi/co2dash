"""Thermal hydrogenation engine: loop algebra, limits, route dispatch, and the
published-plant check (JRC EUR 27629 EN, 2016)."""
import dataclasses

import numpy as np
import pytest

from co2dash import assess, load_scenario_text
from co2dash.decision import cost_breakdown, route_of
from co2dash.portfolio import compare
from co2dash.reactions import ROUTES, THERMAL, get_route
from co2dash.report import (build_manifest, decision_brief, method_limits,
                            reaction_key, scenario_to_yaml)
from co2dash.techno_economic import evaluate_array
from co2dash.thermal import (ThermalScenario, carbon_per_pass, loop_yield,
                             recycle_mol_per_mol_product)
from co2dash.validation_thermal import jrc_scenario, validate_jrc2016


def base():
    return jrc_scenario()


# ------------------------------------------------------------- stoichiometry
def test_stoichiometry_from_molar_masses():
    r = get_route("methanol_thermal").reaction
    assert r.kg_co2_per_kg_prod == pytest.approx(44.01 / 32.04, rel=1e-12)
    assert r.kg_h2_per_kg_prod == pytest.approx(3 * 2.016 / 32.04, rel=1e-12)
    assert get_route("methanol_thermal").kind == THERMAL
    assert get_route("MeOH_thermal") is ROUTES["methanol_thermal"]
    with pytest.raises(KeyError):
        get_route("ammonia")


# ---------------------------------------------------------------- loop algebra
def test_loop_yield_limits():
    assert loop_yield(0.2, 0.0) == pytest.approx(1.0)       # no purge: nothing lost
    assert loop_yield(0.2, 1.0) == pytest.approx(0.2)       # once-through
    assert loop_yield(1.0, 0.3) == pytest.approx(1.0)       # full conversion


def test_loop_yield_is_the_carbon_balance():
    """Fresh feed = product + purged carbon, at steady state."""
    x, xi, n = 0.17, 0.04, 1.0
    product, purged = x * n, xi * (1 - x) * n
    assert loop_yield(x, xi) == pytest.approx(product / (product + purged))
    # recycled gas: 4 mol (CO2 + 3 H2) per mol unconverted carbon kept
    assert recycle_mol_per_mol_product(x, xi, 3.0) == pytest.approx(
        4.0 * (1 - x) * (1 - xi) / x)


def test_selectivity_enters_only_through_the_product():
    assert carbon_per_pass(0.4, 0.5) == pytest.approx(carbon_per_pass(0.2, 1.0))
    assert float(carbon_per_pass(0.5, 1.7)) == pytest.approx(0.5)   # clipped


def test_better_catalyst_never_costs_more():
    s = base()
    for f, hi in (("co2_conversion", 0.5), ("space_time_yield", 5.0),
                  ("catalyst_lifetime_h", 30000.0)):
        better = dataclasses.replace(s, **{f: hi})
        assert better.evaluate()["lcop_usd_per_kg"] <= s.evaluate()["lcop_usd_per_kg"]


def test_cost_terms_sum_to_lcop_and_scalar_matches_array():
    s = base()
    ev = s.evaluate()
    assert sum(cost_breakdown(s).values()) == pytest.approx(ev["lcop_usd_per_kg"])
    arr = evaluate_array(s, {"co2_conversion": np.array([0.1, 0.22, 0.4])})
    assert arr["lcop_usd_per_kg"][1] == pytest.approx(ev["lcop_usd_per_kg"])
    assert not any(k.startswith("_") for k in arr)


def test_compression_grows_with_pressure_and_recycle():
    s = dataclasses.replace(base(), p_feed_co2_bar=1.0, p_feed_h2_bar=30.0,
                            loop_pressure_drop_bar=3.0, compressor_efficiency=0.7)
    e = s.evaluate()
    assert e["e_compression_feed_kwh_per_kg"] > 0
    assert e["e_compression_recycle_kwh_per_kg"] > 0
    hi_p = dataclasses.replace(s, pressure_bar=150.0).evaluate()
    assert hi_p["e_compression_feed_kwh_per_kg"] > e["e_compression_feed_kwh_per_kg"]
    low_x = dataclasses.replace(s, co2_conversion=0.05).evaluate()
    assert (low_x["e_compression_recycle_kwh_per_kg"]
            > e["e_compression_recycle_kwh_per_kg"])


def test_fuel_use_cannot_be_climate_positive():
    """phi = 1: the carbon is re-emitted, so every emission is a net loss."""
    s = dataclasses.replace(base(), release_fraction=1.0)
    assert s.evaluate()["net_abatement_kg_per_kg"] < 0
    assert not np.isfinite(s.evaluate()["mac_usd_per_kg_co2"])


def test_breakeven_grid_is_where_net_is_zero():
    s = base()
    istar = s.evaluate()["breakeven_grid_intensity"]
    at = dataclasses.replace(s, grid_intensity=istar).evaluate()
    assert at["net_abatement_kg_per_kg"] == pytest.approx(0.0, abs=1e-9)


# ------------------------------------------------------- published-plant check
ROWS = {r["quantity"]: r for r in validate_jrc2016()}


def test_jrc_validation_rows_within_stated_tolerance():
    # tolerances: the rounding of the published tables (3-4 significant figures)
    for q, tol in (("H2 fed", 1e-3),
                   ("net CO2, grid-powered electrolyser", 1e-3),
                   ("CO2 used, renewable electrolyser", 5e-3),
                   ("variable cost of production", 1e-3)):
        assert abs(ROWS[q]["rel_diff"]) < tol, (q, ROWS[q])


def test_jrc_loop_yield_prediction_is_an_upper_bound():
    r = ROWS["overall carbon yield of the loop"]
    assert r["kind"] == "prediction"
    assert r["published"] < r["model"] < 1.0        # documented: one purge only
    assert r["rel_diff"] < 0.04


# ------------------------------------------------------------- route dispatch
def test_assess_and_compare_run_on_a_thermal_scenario():
    s = dataclasses.replace(base(), h2_elec_kwh_per_kg=0.0)   # renewable H2
    a = assess(s, 0.3, label="jrc", n_mc=4000, seed=1)
    assert route_of(s) == "thermal"
    assert set(a.costs) >= {"catalyst", "hydrogen", "electricity"}
    assert {t.field for t in a.targets} >= {"co2_conversion", "selectivity"}
    assert "faradaic_efficiency" not in {t.field for t in a.targets}
    assert "faradaic_efficiency" not in a.distributions
    assert a.plant["co2_feed_t_per_yr"] == pytest.approx(
        s.evaluate()["co2_feed_kg_per_kg"] * s.annual_production_kg / 1e3)
    rows = compare([("a", s, None), ("b", base(), None)], 0.3, n_mc=2000)
    assert "overall yield" in rows[0] and "FE" not in rows[0]


def test_thermal_yaml_round_trip_and_manifest():
    s = base()
    assert reaction_key(s) == "methanol_thermal"
    text = scenario_to_yaml(s)
    s2, reg = load_scenario_text(text)
    assert isinstance(s2, ThermalScenario)
    assert s2.evaluate()["lcop_usd_per_kg"] == pytest.approx(s.evaluate()["lcop_usd_per_kg"])
    a = assess(s2, 0.3, registry=reg, n_mc=2000)
    m = build_manifest(a, s2, registry=reg)
    assert m["method"]["route"] == "thermal"
    assert m["validation"]["limitations"] == method_limits(s2)
    brief = decision_brief(a, s2, m)
    assert "Catalyst replacement" in brief and "Overall loop yield" in brief
    assert "Faradaic efficiency is an input" not in brief


def test_thermal_yaml_rejects_electrochemical_fields():
    from co2dash import ScenarioError
    with pytest.raises(ScenarioError):
        load_scenario_text("reaction: methanol_thermal\nfaradaic_efficiency: 0.5\n")


def test_external_heat_adds_cost_and_emissions_and_is_zero_by_default():
    s = base()
    assert s.cost_terms()["heat"] == 0.0
    h = dataclasses.replace(s, heat_kwh_per_kg=0.5, c_heat=0.04, heat_carbon_intensity=0.2)
    assert h.cost_terms()["heat"] == pytest.approx(0.02)
    assert (h.evaluate()["lcop_usd_per_kg"] - s.evaluate()["lcop_usd_per_kg"]
            == pytest.approx(0.02))
    assert (s.evaluate()["net_abatement_kg_per_kg"] - h.evaluate()["net_abatement_kg_per_kg"]
            == pytest.approx(0.1))
    assert sum(h.cost_terms().values()) == pytest.approx(h.evaluate()["lcop_usd_per_kg"])
