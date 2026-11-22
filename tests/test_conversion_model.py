"""Conversion and selectivity models on TheMeCat: data integrity and the
held-out results the documentation and the app quote."""
import json
import os

import numpy as np
import pytest

pytest.importorskip("sklearn")
from co2dash import conversion_model as cm                # noqa: E402
from conftest import REPO_ROOT                            # noqa: E402


@pytest.fixture(scope="module")
def data():
    return cm.load_dataset()


def test_dataset_is_the_published_file(data):
    assert len(data) == 821 and data["doi"].nunique() == 52
    assert data["CO2_conversion"].notna().sum() == 805
    assert data["selectivity_CH3OH"].notna().sum() == 779
    ok = data.dropna(subset=["CO2_conversion", "selectivity_CH3OH", "yield_CH3OH"])
    diff = (ok.CO2_conversion * ok.selectivity_CH3OH / 100 - ok.yield_CH3OH).abs()
    assert diff.median() < 0.01            # yield = conversion x selectivity, as reported


def test_a_modified_file_is_refused(tmp_path):
    bad = tmp_path / "x.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="sha256"):
        cm.load_dataset(str(bad))


def test_missing_numbers_are_flagged_not_imputed(data):
    enc = cm.Encoder.fit(data)
    X = enc.transform(data.iloc[:50])
    i = enc.names.index("log10_GHSV_nlph_gcat")
    known = X[:, i + 1]
    assert set(np.unique(known)) <= {0.0, 1.0}
    assert (X[known == 0, i] == -1.0).all()


@pytest.fixture(scope="module")
def evaluation(data):
    return {t: cm.evaluate(t, data) for t in ("conversion", "selectivity")}


def test_recorded_results_are_reproduced(evaluation):
    with open(os.path.join(REPO_ROOT, "results",
                           "conversion_selectivity_evaluation_2026-11-22.json")) as fh:
        rec = json.load(fh)
    for t in ("conversion", "selectivity"):
        for s in ("random", "by_publication", "by_family"):
            for m in ("median", "linear", "forest"):
                assert evaluation[t]["schemes"][s][m]["mae_points"] == pytest.approx(
                    rec[t]["schemes"][s][m]["mae_points"], abs=0.3), (t, s, m)


def test_the_claims_the_app_makes_hold(evaluation):
    """If these change, the page text and the documentation must change too."""
    c, s = evaluation["conversion"]["schemes"], evaluation["selectivity"]["schemes"]
    assert c["random"]["forest"]["r2"] > 0.8 and s["random"]["forest"]["r2"] > 0.7
    assert 0.0 < c["by_publication"]["forest"]["r2"] < 0.4            # weak
    assert c["by_publication"]["forest"]["mae_points"] < c["by_publication"]["median"]["mae_points"]
    assert s["by_publication"]["forest"]["r2"] < 0.1                  # no skill
    assert c["by_family"]["forest"]["r2"] < 0 and s["by_family"]["forest"]["r2"] < 0


def test_fit_predict_and_required_inputs(data):
    m = cm.fit("conversion", data)
    out = m.predict({"active_comp_1": "Cu", "temperature_k": 523.0, "pressure_bar": 30.0,
                     "pH2_pCO2_ratio": 3.0})
    assert 0 <= out["lo"] <= out["value"] <= out["hi"] <= 100
    with pytest.raises(KeyError):
        m.predict({"active_comp_1": "Cu", "temperature_k": 523.0})
