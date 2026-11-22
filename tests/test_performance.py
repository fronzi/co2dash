"""Literature yield model: data integrity, the derived conversion, and the
held-out results that the documentation quotes."""
import json
import os

import numpy as np
import pytest

pytest.importorskip("sklearn")
from co2dash import performance as pf                     # noqa: E402
from conftest import REPO_ROOT                            # noqa: E402


@pytest.fixture(scope="module")
def data():
    return pf.load_dataset()


def test_dataset_is_the_published_file(data):
    assert len(data) == 1234 and data["doi"].nunique() == 109
    assert set(data["family"]) == {"Cu", "In2O3", "Pd", "ZnO-ZrO2"}
    assert (data["sty_mg_g_h"] > 0).all()


def test_a_modified_file_is_refused(tmp_path):
    bad = tmp_path / "x.xlsx"
    bad.write_bytes(b"not the dataset")
    with pytest.raises(ValueError, match="sha256"):
        pf.load_dataset(str(bad))


def test_carbon_per_pass_is_a_mole_balance():
    # 1 g cat, GHSV 22414 cm3/h = 1 mol/h of feed, H2/CO2 = 3 -> 0.25 mol CO2/h.
    # 10 % of it to methanol = 0.025 mol/h = 0.801 g/h = 801 mg/h.
    x = pf.carbon_per_pass(0.025 * pf.M_MEOH_G * 1000, pf.V_M_CM3, 3.0)
    assert float(x) == pytest.approx(0.10)
    assert pf.V_M_CM3 == pytest.approx(22414, rel=1e-4)


def test_encoder_reports_what_is_outside_the_data(data):
    enc = pf.Encoder.fit(data)
    row = data.iloc[0].to_dict()
    assert enc.applicability(row) == [] or all("fewer than" in m
                                               for m in enc.applicability(row))
    row.update(temperature_k=900.0, family="Unobtainium")
    msgs = " ".join(enc.applicability(row))
    assert "temperature_k" in msgs and "Unobtainium" in msgs


@pytest.fixture(scope="module")
def evaluation(data):
    return pf.evaluate(data)


def test_recorded_results_are_reproduced(evaluation):
    """The numbers in docs/PERFORMANCE_MODEL.md come from this file."""
    with open(os.path.join(REPO_ROOT, "results", "sty_model_evaluation_2026-11-22.json")) as fh:
        rec = json.load(fh)
    for scheme in ("random", "by_publication", "by_family"):
        for m in ("median", "linear", "forest"):
            assert evaluation["schemes"][scheme][m]["r2"] == pytest.approx(
                rec["schemes"][scheme][m]["r2"], abs=0.02), (scheme, m)


def test_the_honest_split_is_much_worse_than_the_random_one(evaluation):
    """Guards the claim the documentation makes. If this ever fails because the
    by-publication score improved, the documentation must be rewritten."""
    s = evaluation["schemes"]
    assert s["random"]["forest"]["r2"] > 0.8
    assert s["by_publication"]["forest"]["r2"] < 0.5
    assert s["by_family"]["forest"]["r2"] < 0.3
    assert s["by_publication"]["forest"]["mae_log10"] < s["by_publication"]["median"]["mae_log10"]


def test_interval_covers_held_out_publications(evaluation):
    iv = evaluation["interval"]
    assert abs(iv["coverage_held_out"] - iv["nominal"]) < 0.05
    assert iv["factor"] > 3            # it is wide, and the docs say so


def test_publication_folds_keep_papers_whole_and_do_not_depend_on_sklearn(data):
    dois = data["doi"].to_numpy()
    folds = pf.publication_folds(dois, seed=3)
    assert sorted(np.concatenate([te for _, te in folds])) == list(range(len(dois)))
    for tr, te in folds:
        assert not set(dois[tr]) & set(dois[te])
    again = pf.publication_folds(dois, seed=3)
    assert all((a[1] == b[1]).all() for a, b in zip(folds, again))
    other = pf.publication_folds(dois, seed=4)
    assert any(len(a[1]) != len(b[1]) or (a[1] != b[1]).any() for a, b in zip(folds, other))


def test_repeated_partition_record_supports_what_the_app_says():
    """Reads the recorded 50-partition run (pipelines/repeated_publication_cv.py);
    does not recompute it. If the record changes, the page and docs must too."""
    from co2dash import conversion_model as cm
    for env in ("sklearn-1.7.2", "sklearn-1.9.1"):
        with open(os.path.join(REPO_ROOT, "results", "repeated_publication_cv_2026-11-22",
                               env, "summary.json")) as fh:
            t = json.load(fh)["targets"]
        assert all(v["partitions_done"] == 50 for v in t.values())
        assert t["yield"]["forest_beats_median_share"] == 1.0
        assert 0.3 < t["yield"]["forest"]["r2"]["p05"] and t["yield"]["forest"]["r2"]["p95"] < 0.45
        assert t["conversion"]["forest_beats_median_share"] < 0.9        # withheld
        assert t["conversion"]["forest"]["r2"]["p05"] < 0
        assert t["selectivity"]["half_width_pooled"] > 45                # unusable
        assert t["yield"]["half_width_pooled"] <= pf.HALF_WIDTH_LOG10 < 0.87
        for k in ("conversion", "selectivity"):
            assert t[k]["half_width_pooled"] <= cm.HALF_WIDTH_POINTS[k] + 0.03


def test_fit_and_predict(data):
    m = pf.fit(data)
    row = data.iloc[10].to_dict()
    out = m.predict(row)
    assert out["sty_lo"] < out["sty_mg_g_h"] < out["sty_hi"]
    assert out["sty_hi"] / out["sty_mg_g_h"] == pytest.approx(10 ** m.half_width_log10)
    assert m.half_width_log10 == pf.HALF_WIDTH_LOG10
    assert out["x_per_pass"] == pytest.approx(float(pf.carbon_per_pass(
        out["sty_mg_g_h"], row["ghsv_cm3_g_h"], row["h2_co2"])))
    with pytest.raises(KeyError):
        m.predict({"family": "Cu"})
