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
PAGES = ["decision", "economics", "compare", "discovery", "report", "methods"]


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
    assert shown["P(net abatement > 0)"] == f"{a.p_net_positive:.0%}"
    assert shown["Levelised cost ($/kg)"] == f"{a.kpis['lcop_usd_per_kg']:.2f}"
    assert at.subheader[0].value == a.verdict


def test_default_conventional_price_follows_the_product():
    """The lever scenario used one hard-coded price (0.40 $/kg) for every
    product; it must be the sourced default of the selected product."""
    from co2dash.defaults import CONVENTIONAL_PRICE
    at = _run()
    assert at.session_state["ctx"]["base"].lcop_conventional == CONVENTIONAL_PRICE["co"].value
    at.sidebar.selectbox[0].select("Methanol (6 e⁻)").run()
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
    _upload(at, "dft", _example("test_kit", "SYNTHETIC_HEA_workbook.xlsx"))
    at.run()
    if page != "decision":
        at.switch_page(os.path.join("app_pages", f"{page}.py")).run()
    assert not at.exception, [e.value for e in at.exception]
    c = at.session_state["ctx"]
    assert c["registry"] is not None
    assert c["assessment"].distribution_basis == "data tiers"
    assert {f["role"] for f in c["files"]} == {"scenario", "measurements", "DFT workbook"}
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


def test_synthetic_workbook_is_labelled_synthetic():
    at = _fresh()
    _upload(at, "dft", _example("test_kit", "SYNTHETIC_HEA_workbook.xlsx")).run()
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    assert not at.exception
    assert any("Synthetic demonstration workbook" in w.value for w in at.warning)


def test_measured_rows_with_errors_are_excluded_not_repaired():
    at = _fresh()
    _upload(at, "ud_csv", _example("test_kit", "measurements_edge_cases.csv")).run()
    at.switch_page(os.path.join("app_pages", "compare.py")).run()
    assert not at.exception
    assert any("impossible-FE" in e.value and "not evaluated" in e.value for e in at.error)
    assert all("impossible-FE" not in r["option"]
               for r in at.session_state["measured_rows"])


def _discovery():
    at = _fresh()
    _upload(at, "dft", _example("test_kit", "SYNTHETIC_HEA_workbook.xlsx")).run()
    at.switch_page(os.path.join("app_pages", "discovery.py")).run()
    return at


def _press_predict(at):
    next(b for b in at.button if b.label == "Predict").click().run()
    return at


def test_relative_mode_derives_no_voltage_and_keeps_the_assumed_one():
    at = _press_predict(_discovery())
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["chain_result"]["res"].v_cell is None
    assert "chain_v_cell" not in at.session_state
    assert at.session_state["ctx"]["kpi_origin"]["cell_voltage"] == "assumed"


def test_unsourced_anchor_drives_the_verdict_but_is_flagged_unquotable():
    at = _discovery()
    mode = next(g for g in at.button_group if g.label == "Energy reference")
    mode.set_value("anchored").run()
    _press_predict(at)
    assert not at.exception, [e.value for e in at.exception]
    res = at.session_state["chain_result"]["res"]
    c = at.session_state["ctx"]
    if res.v_cell is None:                      # desorption/None branch: nothing pushed
        assert c["kpi_origin"]["cell_voltage"] == "assumed"
        return
    assert c["base"].cell_voltage == pytest.approx(res.v_cell)
    assert c["kpi_origin"]["cell_voltage"] == "DFT"
    assert c["chain_unsourced"] is True and c["warnings"]


def test_absolute_mode_refuses_placeholder_zero_energies():
    at = _discovery()
    mode = next(g for g in at.button_group if g.label == "Energy reference")
    mode.set_value("absolute").run()
    _press_predict(at)
    assert not at.exception
    assert any("Not computed" in e.value for e in at.error)
    assert "chain_v_cell" not in at.session_state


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
    shown = {m.label: m.value for m in at.metric}
    assert shown["Surfaces"] == "9"
    assert at.session_state["ctx"]["files"] == []          # nothing was uploaded
