"""Decision, portfolio and export layers: algebraic identities and round-trips.

Nothing here checks a number against a remembered value: every assertion is an
identity the equations must satisfy, or agreement between two code paths.
"""
import dataclasses
import io
import json
import zipfile

import numpy as np
import pytest

from co2dash import (assess, breakevens, build_manifest, classify, compare,
                     cost_breakdown, decision_brief, export_bundle,
                     lever_targets, load_scenario, load_scenario_text,
                     plant_scale, region_sweep, scenario_to_yaml, ScenarioError)
from co2dash.decision import (FEASIBLE, MARGINAL, NOT_CLIMATE_POSITIVE,
                              NOT_FEASIBLE, distributions_for)
from co2dash.energy import COUNTRY_PROFILES
from co2dash.recommend import recommend
from conftest import SCENARIO_CO, SCENARIO_METHANOL, example

CP = 0.30


@pytest.fixture(scope="module")
def co():
    return load_scenario(example(SCENARIO_CO))


def test_classify_gates_on_climate_first():
    assert classify(0.49, 1.0) == NOT_CLIMATE_POSITIVE
    assert classify(0.9, 0.5) == FEASIBLE
    assert classify(0.9, 0.15) == MARGINAL
    assert classify(0.9, 0.149) == NOT_FEASIBLE


def test_cost_terms_sum_to_lcop(co):
    s, _ = co
    assert sum(cost_breakdown(s).values()) == pytest.approx(
        s.evaluate()["lcop_usd_per_kg"], rel=1e-12)


def test_breakevens_are_roots_of_the_engine(co):
    s, _ = co
    be = breakevens(s, CP)
    at_grid = dataclasses.replace(s, grid_intensity=be["grid_intensity"])
    assert at_grid.evaluate()["net_abatement_kg_per_kg"] == pytest.approx(0.0, abs=1e-12)
    # the break-even carbon price IS the MAC
    assert be["carbon_price"] == pytest.approx(s.evaluate()["mac_usd_per_kg_co2"])
    if be["c_elec_for_carbon_price"] is not None:
        at = dataclasses.replace(s, c_elec=be["c_elec_for_carbon_price"])
        assert at.evaluate()["mac_usd_per_kg_co2"] == pytest.approx(CP, rel=1e-9)
    if be["c_elec_for_parity"] is not None:
        at = dataclasses.replace(s, c_elec=be["c_elec_for_parity"])
        assert at.evaluate()["lcop_usd_per_kg"] == pytest.approx(s.lcop_conventional, rel=1e-9)


def test_no_carbon_price_breakeven_without_net_abatement(co):
    s, _ = co
    dirty = dataclasses.replace(s, grid_intensity=0.9)
    assert dirty.evaluate()["net_abatement_kg_per_kg"] < 0
    be = breakevens(dirty, CP)
    assert be["carbon_price"] is None and be["c_elec_for_carbon_price"] is None


def test_plant_scale_is_per_kg_times_production(co):
    s, _ = co
    ev, pl = s.evaluate(), plant_scale(s)
    assert pl["net_abatement_t_per_yr"] * 1e3 == pytest.approx(
        ev["net_abatement_kg_per_kg"] * s.annual_production_kg)
    assert pl["mean_power_MW"] * 8760 * 1e3 == pytest.approx(
        ev["e_elec_kwh_per_kg"] * s.annual_production_kg)


def test_a_reported_target_actually_reaches_viability(co):
    s, _ = co
    for t in lever_targets(s, CP):
        if t.reachable:
            ev = dataclasses.replace(s, **{t.field: t.target}).evaluate()
            assert ev["net_abatement_kg_per_kg"] > 0
            assert ev["mac_usd_per_kg_co2"] < CP


def test_assessment_agrees_with_the_recommender(co):
    """The headline verdict and the recommendation panel must be one Monte-Carlo."""
    s, reg = co
    a = assess(s, CP, registry=reg, n_mc=20_000)
    r = recommend(s, CP, n_mc=20_000, distributions=a.distributions)
    assert r.verdict == a.verdict
    assert r.p_feasible == pytest.approx(a.p_feasible)
    assert r.mac_median == pytest.approx(a.mac_median_per_t)


def test_assessment_is_seed_reproducible_and_strict_json(co):
    s, reg = co
    a, b = assess(s, CP, registry=reg), assess(s, CP, registry=reg)
    assert a.to_dict() == b.to_dict()
    json.dumps(a.to_dict(), allow_nan=False)
    meth, _ = load_scenario(example(SCENARIO_METHANOL))
    bad = assess(dataclasses.replace(meth, grid_intensity=0.7), CP)
    assert bad.verdict == NOT_CLIMATE_POSITIVE
    json.dumps(bad.to_dict(), allow_nan=False)        # inf MAC must not leak as Infinity


def test_distributions_follow_an_override(co):
    s, reg = co
    moved = dataclasses.replace(s, grid_intensity=0.4)
    assert distributions_for(moved, reg)["grid_intensity"][1] == pytest.approx(0.4)


def test_region_sweep_covers_every_profile_and_only_moves_the_grid(co):
    s, reg = co
    rows = region_sweep(s, CP, registry=reg, n_mc=4000)
    assert {r["region"] for r in rows} == {p.name for p in COUNTRY_PROFILES.values()}
    by = {r["region"]: r for r in rows}
    for p in COUNTRY_PROFILES.values():
        expect = dataclasses.replace(s, grid_intensity=p.grid_intensity.value).evaluate()
        assert by[p.name]["net abatement (kg CO2/kg)"] == pytest.approx(
            expect["net_abatement_kg_per_kg"], abs=5e-4)
    # monotone: a dirtier grid can never abate more
    ordered = sorted(rows, key=lambda r: r["grid (kg CO2/kWh)"])
    nets = [r["net abatement (kg CO2/kg)"] for r in ordered]
    assert nets == sorted(nets, reverse=True)


def test_compare_ranks_by_decision_and_blanks_undefined_mac(co):
    s, reg = co
    dirty = dataclasses.replace(s, grid_intensity=0.9)
    rows = compare([("dirty", dirty, None), ("base", s, reg)], CP, n_mc=4000)
    assert [r["option"] for r in rows] == ["base", "dirty"]
    assert rows[1]["MAC nominal ($/t CO2)"] is None


def test_scenario_yaml_round_trip(co):
    s, reg = co
    s2, reg2 = load_scenario_text(scenario_to_yaml(s, reg))
    assert s2 == s
    assert reg2.entries["capex_total"].tier == reg.entries["capex_total"].tier
    assert reg2.entries["c_elec"].source == reg.entries["c_elec"].source
    # without a registry: values survive, and an override is annotated with one
    assert load_scenario_text(scenario_to_yaml(s))[0] == s
    moved = dataclasses.replace(s, grid_intensity=0.4)
    assert "overridden in the app" in scenario_to_yaml(moved, reg)


@pytest.mark.parametrize("text, needle", [
    ("- a\n- b\n", "mapping"),
    ("reaction: co\nbogus: 1\n", "unknown field"),
    ("reaction: co\nfaradaic_efficiency: 0.9\n", "missing required"),
    ("reaction: unobtainium\n", "Unknown reaction"),
    ("reaction: co\nfaradaic_efficiency: {value: 0.9, tier: GUESSED}\n", "GUESSED"),
    ("reaction: co\nfaradaic_efficiency: high\n", "faradaic_efficiency"),
    ("a: [1, 2\n", "not valid YAML"),
])
def test_bad_scenario_files_fail_with_a_readable_message(text, needle):
    with pytest.raises(ScenarioError, match=needle):
        load_scenario_text(text)


def test_bundle_contents_and_checksums(co):
    s, reg = co
    a = assess(s, CP, registry=reg, label="test")
    man = build_manifest(a, s, registry=reg,
                         inputs=[{"role": "scenario", "name": "x.yaml", "sha256": "0" * 64}],
                         kpi_origin={"faradaic_efficiency": "assumed"})
    assert man["schema_version"] == 1 and man["randomness"]["seed"] == 0
    assert man["inputs"]["scenario"]["capex_total"]["tier"] == "ESTIMATED"
    brief = decision_brief(a, s, man)
    assert a.verdict in brief and "Limits of this analysis" in brief
    assert f"{a.mac_median_per_t:,.0f} $/t" in brief
    z = zipfile.ZipFile(io.BytesIO(export_bundle(a, s, man, brief, registry=reg)))
    assert {"decision_brief.md", "manifest.json", "scenario.yaml",
            "mc_percentiles.csv", "SHA256SUMS.txt"} <= set(z.namelist())
    import hashlib
    for line in z.read("SHA256SUMS.txt").decode().splitlines():
        h, name = line.split("  ")
        assert hashlib.sha256(z.read(name)).hexdigest() == h
    assert load_scenario_text(z.read("scenario.yaml").decode())[0] == s
    json.loads(z.read("manifest.json"))


def test_brief_never_prints_a_number_for_an_undefined_mac():
    meth, _ = load_scenario(example(SCENARIO_METHANOL))
    s = dataclasses.replace(meth, grid_intensity=0.7)
    a = assess(s, CP, label="dirty methanol")
    brief = decision_brief(a, s, build_manifest(a, s))
    assert "not defined" in brief and "inf" not in brief.lower().replace("information", "")
