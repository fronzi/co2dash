"""Workflow tests of the Streamlit application (headless, via AppTest).

They check that every page renders without an exception for the default levers,
for a loaded scenario file, and for a rejected one — and that what the page
shows is the number the core computes. They do not check layout or usability.
"""
import os

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest          # noqa: E402

from conftest import REPO_ROOT                    # noqa: E402

APP = os.path.join(REPO_ROOT, "app", "streamlit_app.py")
PAGES = ["decision", "economics", "compare", "discovery", "report", "methods", "guide"]


def _fresh(process="Electrolysis", timeout=90):
    """A started app on the given process. The app opens on thermal
    hydrogenation; the electrolysis tests switch explicitly."""
    at = AppTest.from_file(APP, default_timeout=timeout)
    at.run()
    if process != "Thermal hydrogenation":
        next(g for g in at.sidebar.button_group if g.label == "Process"
             ).set_value(process).run()
    return at


def _run(page=None, process="Electrolysis"):
    at = _fresh(process)
    if page:
        at.switch_page(os.path.join("app_pages", f"{page}.py")).run()
    return at


@pytest.mark.parametrize("process", ["Thermal hydrogenation", "Electrolysis"])
@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_on_the_default_levers(page, process):
    at = _run(page, process)
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.title) == 1


def test_decision_page_shows_the_core_numbers():
    from co2dash import assess
    at = _run()
    c = at.session_state["ctx"]
    a = assess(c["base"], c["carbon_price"], label=c["label"])
    assert c["assessment"].to_dict() == a.to_dict()
    shown = {m.label: m.value for m in at.metric}
    assert shown["Chance it removes CO₂"] == f"{a.p_net_positive:.0%}"
    assert shown["Levelised cost ($/kg)"] == f"{a.kpis['lcop_usd_per_kg']:.2f}"
    assert at.subheader[0].value == a.verdict


def test_default_conventional_price_follows_the_product():
    """The lever scenario used one hard-coded price (0.40 $/kg) for every
    product; it must be the sourced default of the selected product."""
    from co2dash.defaults import CONVENTIONAL_PRICE
    at = _run()
    assert at.session_state["ctx"]["base"].lcop_conventional == CONVENTIONAL_PRICE["co"].value
    next(s for s in at.sidebar.selectbox if s.label == "Product the cell makes"
         ).select("Methanol (6 e⁻)").run()
    assert not at.exception
    assert (at.session_state["ctx"]["base"].lcop_conventional
            == CONVENTIONAL_PRICE["methanol"].value)
    assert at.session_state["ctx"]["base"].n_electrons == 6


def test_a_dirty_grid_flips_the_verdict_and_says_why():
    at = _run()
    region = next(s for s in at.sidebar.selectbox if "region" in s.label)
    region.select("India").run()
    assert not at.exception
    assert at.session_state["ctx"]["assessment"].verdict == "Not climate-positive"
    assert any("must be below" in w.value for w in at.warning)


def test_report_page_builds_a_consistent_bundle():
    at = _run("report")
    assert not at.exception
    a = at.session_state["ctx"]["assessment"]
    text = " ".join(m.value for m in at.markdown)
    assert a.verdict in text and "Limits of this analysis" in text


# ------------------------------------------------------------- with uploads
def _upload(at, key, path):
    up = next(u for u in at.sidebar.file_uploader if u.key == key)
    with open(path, "rb") as fh:
        up.upload(os.path.basename(path), fh.read())
    return at


def _example(*parts):
    return os.path.join(REPO_ROOT, "examples", *parts)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_all_three_inputs_loaded(page):
    at = _fresh()
    _upload(at, "yaml_up", _example("example_SCENARIO_CO2-to-CO.yaml")).run()
    _upload(at, "ud_csv", _example("test_kit", "measurements_edge_cases.csv"))
    _upload(at, "desc", _example("test_kit", "SYNTHETIC_oxide_descriptors.csv"))
    at.run()
    if page != "decision":
        at.switch_page(os.path.join("app_pages", f"{page}.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    c = at.session_state["ctx"]
    assert c["registry"] is not None
    assert c["assessment"].distribution_basis == "data tiers"
    assert {f["role"] for f in c["files"]} == {"scenario", "measurements", "oxide descriptors"}
    assert all(len(f["sha256"]) == 64 for f in c["files"])


def test_loaded_scenario_matches_the_loader():
    from co2dash import load_scenario
    at = _fresh()
    path = _example("example_SCENARIO_CO2-to-CO.yaml")
    _upload(at, "yaml_up", path).run()
    assert at.session_state["ctx"]["base"] == load_scenario(path)[0]


def test_a_broken_scenario_file_is_rejected_loudly_and_not_used(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("reaction: co\nfaradaic_efficiency: 0.9\n")
    at = _fresh()
    _upload(at, "yaml_up", str(bad)).run()
    assert not at.exception
    assert any("was not used" in e.value for e in at.sidebar.error)
    c = at.session_state["ctx"]
    assert c["registry"] is None and c["label"].startswith("What-if levers")
    assert c["warnings"]                       # carried into the exported report


def test_measured_rows_with_errors_are_excluded_not_repaired():
    at = _fresh()
    _upload(at, "ud_csv", _example("test_kit", "measurements_edge_cases.csv")).run()
    at.switch_page(os.path.join("app_pages", "compare.py")).run()
    assert not at.exception
    assert any("impossible-FE" in e.value and "not evaluated" in e.value for e in at.error)
    assert all("impossible-FE" not in r["option"]
               for r in at.session_state["measured_rows"])


# ------------------------------------------------------- thermal hydrogenation
def test_the_app_opens_on_thermal_hydrogenation_and_shows_the_core_numbers():
    from co2dash import assess
    from co2dash.thermal import ThermalScenario
    at = _fresh("Thermal hydrogenation")
    c = at.session_state["ctx"]
    assert c["thermal"] and isinstance(c["base"], ThermalScenario)
    a = assess(c["base"], c["carbon_price"], label=c["label"])
    assert c["assessment"].to_dict() == a.to_dict()
    shown = {m.label: m.value for m in at.metric}
    assert shown["Overall yield"] == f"{a.kpis['overall_yield']:.1%}"
    assert shown["H₂ fed (kg/kg)"] == f"{a.kpis['h2_feed_kg_per_kg']:.3f}"
    assert set(c["kpi_origin"].values()) == {"assumed"}
    assert not any(u.key in ("dft", "ud_csv") for u in at.sidebar.file_uploader)
    assert set(c) >= {"descriptors"} and "dft" not in c


def test_purchased_hydrogen_removes_the_electrolysis_electricity():
    at = _fresh("Thermal hydrogenation")
    onsite = at.session_state["ctx"]["assessment"].kpis["e_elec_kwh_per_kg"]
    next(g for g in at.sidebar.button_group if g.label == "Hydrogen supply"
         ).set_value("Purchased").run()
    assert not at.exception
    c = at.session_state["ctx"]
    assert c["base"].h2_elec_kwh_per_kg == 0 and c["base"].c_h2 > 0
    assert c["assessment"].kpis["e_elec_kwh_per_kg"] < 0.1 * onsite
    assert c["assessment"].costs["hydrogen"] > 0


def test_thermal_scenario_file_is_loaded_and_reported(tmp_path):
    from co2dash import load_scenario
    path = _example("example_SCENARIO_methanol_thermal_JRC2016.yaml")
    at = _fresh("Thermal hydrogenation")
    _upload(at, "yaml_up", path).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["ctx"]["base"] == load_scenario(path)[0]
    at.switch_page(os.path.join("app_pages", "report.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert "Catalyst replacement" in " ".join(m.value for m in at.markdown)


def test_oxide_screening_reads_a_table_and_labels_synthetic_data():
    at = _fresh("Thermal hydrogenation")
    _upload(at, "desc", _example("test_kit", "SYNTHETIC_oxide_descriptors.csv")).run()
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value == "Oxide screening"
    assert any("Synthetic test data" in w.value for w in at.warning)
    shown = {m.label: m.value for m in at.metric}
    assert shown["Surfaces"] == "3"
    assert shown["Values that are extrapolations"] == "1"
    assert {f["role"] for f in at.session_state["ctx"]["files"]} == {"oxide descriptors"}


def test_a_broken_descriptor_table_is_rejected_with_a_reason(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("material_id,formula\nx,AO\n")
    at = _fresh("Thermal hydrogenation")
    _upload(at, "desc", str(bad)).run()
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    assert not at.exception
    assert any("was not used" in e.value and "missing column" in e.value for e in at.error)


def test_literature_yield_model_page_estimates_and_states_its_limits():
    pytest.importorskip("sklearn")
    at = _fresh("Thermal hydrogenation", timeout=180)
    at.switch_page(os.path.join("app_pages", "yield_model.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("has not seen" in w.value for w in at.warning)
    next(b for b in at.button if b.label == "Estimate").click().run()
    assert not at.exception, [e.value for e in at.exception]
    out = at.session_state["ym_out"]["out"]
    assert out["sty_lo"] < out["sty_mg_g_h"] < out["sty_hi"]
    before = at.session_state["ctx"]["assessment"].to_dict()
    at.run()
    assert at.session_state["ctx"]["assessment"].to_dict() == before   # verdict untouched


def test_oxide_screening_opens_on_the_built_in_table_with_its_warning():
    at = _fresh("Thermal hydrogenation")
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("not adsorption energies" in w.value and "did **not** improve" in w.value
               for w in at.warning)
    assert any("DFT values from a public dataset" in w.value for w in at.warning)
    shown = {m.label: m.value for m in at.metric}
    assert shown["Surfaces"] == "9085"                     # OC22 table is the default
    assert at.session_state["ctx"]["files"] == []          # nothing was uploaded
    assert [o for o in next(s for s in at.segmented_control if s.key == "desc_source"
                            ).options] == ["OC22 DFT: 3,032 oxides", "None"]


def test_oxide_screening_filters_by_element():
    at = _fresh("Thermal hydrogenation")
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    at.multiselect(key="desc_el").set_value(["Zn"]).run()
    at.toggle(key="desc_only").set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    rows = at.dataframe[0].value
    assert len(rows) > 0 and set(rows["oxide"]) <= {"ZnO", "ZnO2"}   # ZnO2: peroxide in OC22


def test_no_alloy_workflow_is_reachable_from_the_app():
    """The app is about metal oxides. The alloy page is parked in app/legacy."""
    for process in ("Thermal hydrogenation", "Electrolysis"):
        at = _fresh(process)
        assert not any(u.key == "dft" for u in at.sidebar.file_uploader)
        at.switch_page(os.path.join("app_pages", "discovery.py")).run()
        assert not at.exception, [e.value for e in at.exception]
        assert at.title[0].value == "Oxide screening"
        text = " ".join(m.value for m in list(at.markdown) + list(at.caption)).lower()
        assert "alloy" not in text and "workbook" not in text
    assert not os.path.exists(os.path.join(REPO_ROOT, "app", "app_pages", "hea_discovery.py"))


def test_neither_conversion_nor_selectivity_is_estimated():
    """Over 50 publication partitions neither model is usable; the page says so
    and offers no estimate of either."""
    pytest.importorskip("sklearn")
    at = _fresh("Thermal hydrogenation", timeout=180)
    at.switch_page(os.path.join("app_pages", "yield_model.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Neither conversion nor selectivity is estimated" in w.value
               for w in at.warning)
    assert any("withdrawn" in i.value for i in at.info)
    assert not any("conversion" in b.label.lower() for b in at.button)
    assert not any("selectivity" in m.label.lower() or "conversion per pass (%)" in m.label
                   for m in at.metric)


def test_decision_page_shows_the_catalyst_headroom_panel():
    at = _fresh("Thermal hydrogenation")
    assert not at.exception, [e.value for e in at.exception]
    assert any(s.value == "Can a better catalyst change this decision?" for s in at.subheader)
    hr = at.session_state["headroom"]
    assert hr.applicable and [c.name for c in hr.cases][0] == "scenario"
    at = _fresh("Electrolysis")
    assert not at.exception, [e.value for e in at.exception]
    assert any("thermal route only" in i.value for i in at.info)


def test_pilot_page_reads_the_synthetic_kit():
    at = _fresh("Thermal hydrogenation")
    at.switch_page(os.path.join("app_pages", "pilot.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value == "Pilot data"
    up = next(u for u in at.file_uploader if u.key == "pilot_up")
    with open(_example("test_kit", "SYNTHETIC_pilot_measurements.csv"), "rb") as fh:
        up.upload("SYNTHETIC_pilot_measurements.csv", fh.read())
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Synthetic test data" in w.value for w in at.warning)
    assert any("above chemical equilibrium" in e.value for e in at.error)
    assert len(at.session_state["pilot_rows"]) == 3


@pytest.mark.parametrize("product, key", [("Methane (Sabatier)", "methane_thermal"),
                                          ("CO (reverse water-gas shift)", "co_thermal")])
def test_other_thermal_products_run_end_to_end(product, key):
    from co2dash.report import reaction_key
    at = _fresh("Thermal hydrogenation")
    at.sidebar.selectbox(key="thermal_product").set_value(product).run()
    assert not at.exception, [e.value for e in at.exception]
    base = at.session_state["ctx"]["base"]
    assert reaction_key(base) == key
    hr = at.session_state["headroom"]
    assert hr.applicable and hr.equilibrium["available"]
    assert any("starting values below are those of the methanol plant" in w.value
               for w in at.sidebar.warning)
    if key == "co_thermal":
        assert base.heat_kwh_per_kg > 0           # reaction enthalpy, not zero


def test_guide_page_renders_the_user_guide():
    at = _fresh("Thermal hydrogenation")
    at.switch_page(os.path.join("app_pages", "guide.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    assert "The three questions it answers" in " ".join(m.value for m in at.markdown)


def test_a_stale_co2dash_module_is_replaced_by_src(monkeypatch):
    """Reproduces the hosted failure: an older co2dash already imported in the
    process (missing a newer name) must not break the app."""
    import sys
    import types
    saved = {k: v for k, v in sys.modules.items()
             if k == "co2dash" or k.startswith("co2dash.")}
    try:
        stale = types.ModuleType("co2dash")
        stale.__version__ = "0.0.0-stale"
        stale.__file__ = "/somewhere/site-packages/co2dash/__init__.py"
        sys.modules["co2dash"] = stale
        sys.modules["co2dash.thermal"] = types.ModuleType("co2dash.thermal")
        at = _fresh("Thermal hydrogenation")
        assert not at.exception, [e.value for e in at.exception]
    finally:                       # the guard re-imports co2dash: restore the
        for k in [k for k in sys.modules  # test process's own modules
                  if k == "co2dash" or k.startswith("co2dash.")]:
            del sys.modules[k]
        sys.modules.update(saved)


@pytest.mark.parametrize("label", [
    "Methanol, EU grid — not climate-positive",
    "Methanol, wind and hypothetical cheap power — feasible",
    "CO by electrolysis"])
def test_bundled_example_scenarios_load_from_the_sidebar(label):
    at = _fresh("Thermal hydrogenation")
    at.sidebar.selectbox(key="example_scenario").set_value(label).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Example loaded" in s.value for s in at.sidebar.success)
    assert at.session_state["ctx"]["files"][0]["role"] == "scenario (bundled example)"


def test_bundled_descriptor_example_reaches_the_screening_page():
    at = _fresh("Thermal hydrogenation")
    at.sidebar.selectbox(key="example_desc").set_value("Zn and Zr oxides (OC22)").run()
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    shown = {m.label: m.value for m in at.metric}
    assert shown["Surfaces"] == "63"


def test_pilot_page_bundled_example():
    at = _fresh("Thermal hydrogenation")
    at.switch_page(os.path.join("app_pages", "pilot.py")).run()
    at.toggle(key="pilot_example").set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.session_state["pilot_rows"]) == 3


def test_the_four_methanol_examples_cover_the_four_verdicts():
    from co2dash.decision import VERDICTS
    seen = set()
    for label in ("Methanol, EU grid — not climate-positive",
                  "Methanol, onshore wind — not feasible at 300 $/t",
                  "Methanol, wind and hypothetical mid-price power — marginal",
                  "Methanol, wind and hypothetical cheap power — feasible"):
        at = _fresh("Thermal hydrogenation")
        at.sidebar.selectbox(key="example_scenario").set_value(label).run()
        assert not at.exception, [e.value for e in at.exception]
        seen.add(at.session_state["ctx"]["assessment"].verdict)
    assert seen == set(VERDICTS)


def test_decision_page_states_the_scenario_before_the_question():
    at = _fresh("Thermal hydrogenation")
    md = [m.value for m in at.markdown]
    head = next(i for i, m in enumerate(md) if m.startswith("#### The scenario being judged"))
    assert "Methanol" in md[head]
    assert any("The question." in m and "300 $ per tonne" in m for m in md)
    text = " ".join(md)
    for word in ("Production", "CO₂ converted per pass", "Electricity price",
                 "Your carbon price"):
        assert word in text
    at.sidebar.selectbox(key="example_scenario").set_value(
        "Methanol, EU grid — not climate-positive").run()
    assert any("bundled example" in cap.value for cap in at.caption)
