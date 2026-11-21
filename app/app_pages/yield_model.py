"""Literature yield model page: what published measurements say about a
catalyst of this kind, and how far that can be trusted."""
import json
import os

import streamlit as st

from co2dash import performance as pf
import ui_common as ui

c = ui.ctx()
RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                       "results", "sty_model_evaluation_2026-11-21.json")

st.title("Literature yield model")
st.caption(f"An empirical model of methanol space-time yield, trained on 1234 "
           f"published measurements. Data: {pf.DATA_SOURCE}.")


@st.cache_resource(show_spinner="Training on the public data", max_entries=1)
def _model():
    d = pf.load_dataset()
    return pf.fit(d), d


@st.cache_data(show_spinner=False, max_entries=1)
def _evaluation() -> dict:
    with open(RESULTS) as fh:
        return json.load(fh)


try:
    model, data = _model()
except ImportError:
    st.error("**This page is not available on this installation.** It needs "
             "scikit-learn (`pip install scikit-learn`). Nothing else in the "
             "app depends on it.", icon=":material/error:")
    st.stop()
except (OSError, ValueError) as exc:
    st.error(f"**The public dataset could not be used.** {exc}",
             icon=":material/error:")
    st.stop()
ev = _evaluation()
pub, rnd, fam = (ev["schemes"][k]["forest"] for k in ("by_publication", "random", "by_family"))
iv = ev["interval"]

st.warning(
    f"**Read this before using a number from this page.** For a catalyst from a "
    f"publication the model has not seen, it explains {pub['r2']:.0%} of the "
    f"variance of log STY and is within a factor of 2 for {pub['within_factor_2']:.0%} "
    f"of measurements. The 90% interval is a factor of {iv['factor']:.1f} either "
    f"way. For a catalyst family it has not seen, it is no better than quoting "
    f"the median of the data (R² {fam['r2']:.2f}). The {rnd['r2']:.0%} obtained on "
    f"a random split is not a measure of this: it mixes measurements from the "
    f"same paper between training and test.", icon=":material/warning:")

t_pred, t_eval = st.tabs(["Estimate a catalyst", "How good is the model"])

with t_pred:
    fam_pick = st.segmented_control("Catalyst family", sorted(data["family"].unique()),
                                    default="In2O3", key="ym_family") or "In2O3"
    sub = data[data["family"] == fam_pick]
    med = sub[list(pf.NUMERIC)].median()

    def _levels(col):
        return ["none"] + [lv for lv in model.encoder.levels[col] if lv != "none"]

    def _mode(col):
        v = sub[col].mode().iloc[0]
        return v if v in _levels(col) else "none"

    with st.form("ym_form", border=True):
        st.caption(f"Starting values are the medians of the {len(sub)} {fam_pick} "
                   f"measurements in the data. They describe the data, not a "
                   f"recommended catalyst.")
        a, b, c3 = st.columns(3)
        row = {"family": fam_pick}
        row["metal_loading_wt"] = a.number_input("Active phase loading (wt%)", 0.0, 100.0,
                                                 float(med["metal_loading_wt"]), 1.0)
        row["support1"] = b.selectbox("Support 1", _levels("support1"),
                                      index=_levels("support1").index(_mode("support1")))
        row["support2"] = c3.selectbox("Support 2", _levels("support2"),
                                       index=_levels("support2").index(_mode("support2")))
        row["promoter1"] = a.selectbox("Promoter", _levels("promoter1"),
                                       index=_levels("promoter1").index(_mode("promoter1")))
        row["promoter1_loading_wt"] = b.number_input("Promoter loading (wt%)", 0.0, 60.0,
                                                     float(med["promoter1_loading_wt"]), 0.5)
        row["promoter2_loading_wt"] = 0.0
        row["sbet_m2_g"] = c3.number_input("BET surface area (m²/g)", 1.0, 1200.0,
                                           float(med["sbet_m2_g"]), 5.0)
        row["calcination_k"] = a.number_input("Calcination temperature (K)", 500.0, 1100.0,
                                              float(med["calcination_k"]), 10.0)
        row["calcination_h"] = b.number_input("Calcination time (h)", 0.5, 12.0,
                                              float(med["calcination_h"]), 0.5)
        row["temperature_k"] = c3.number_input("Reaction temperature (K)", 400.0, 700.0,
                                               float(med["temperature_k"]), 5.0)
        row["pressure_mpa"] = a.number_input("Pressure (MPa)", 0.1, 40.0,
                                             float(med["pressure_mpa"]), 0.5)
        row["ghsv_cm3_g_h"] = b.number_input("GHSV (cm³/h/g catalyst)", 500.0, 150000.0,
                                             float(med["ghsv_cm3_g_h"]), 1000.0)
        row["h2_co2"] = c3.number_input("H₂/CO₂ in the feed", 1.0, 20.0,
                                        float(med["h2_co2"]), 0.5)
        go = st.form_submit_button("Estimate", type="primary", icon=":material/query_stats:")
    if go:
        st.session_state["ym_out"] = {"row": row, "out": model.predict(row)}
    saved = st.session_state.get("ym_out")
    if saved:
        o = saved["out"]
        with st.container(horizontal=True):
            st.metric("Space-time yield (kg/kg cat/h)", f"{o['sty_mg_g_h'] / 1000:.3f}",
                      border=True,
                      help=f"90% interval {o['sty_lo'] / 1000:.3f} to {o['sty_hi'] / 1000:.3f}.")
            st.metric("90% interval (kg/kg cat/h)",
                      f"{o['sty_lo'] / 1000:.3f} – {o['sty_hi'] / 1000:.2f}", border=True)
            st.metric("CO₂ to methanol per pass", f"{o['x_per_pass']:.1%}", border=True,
                      help=f"Derived from the yield, the GHSV and the feed ratio, "
                           f"assuming no inert gas and GHSV at 273.15 K and 1 atm. "
                           f"Interval {o['x_lo']:.1%} to {min(o['x_hi'], 9.99):.0%}.")
        for m in o["outside_training"]:
            st.warning(f"Outside the data: {m}.", icon=":material/explore_off:")
        if o["x_hi"] > 1:
            st.caption("The upper end of the interval implies more methanol than "
                       "the CO₂ fed. The interval is a statistical band on the "
                       "yield and knows no mass balance.")
        st.caption("Nothing here changes the verdict. To test this catalyst in "
                   "the economics, enter the yield as *Space-time yield* and the "
                   "per-pass value as *CO₂ conversion per pass* with selectivity "
                   "1 in the sidebar, and remember the width of the interval. "
                   "Laboratory conditions are not plant conditions: a per-pass "
                   "value measured at one space velocity does not carry over to "
                   "another.")

with t_eval:
    st.markdown("**Held-out performance**, in log₁₀ of the yield. Three ways of "
                "holding data out; the second is the one that matches a new catalyst.")
    LAB = {"random": "random 5-fold (same papers on both sides)",
           "by_publication": "by publication (5 folds, unseen papers)",
           "by_family": "by family (unseen catalyst family)"}
    NAME = {"median": "median of the training data", "linear": "linear model",
            "forest": "random forest (used here)"}
    st.dataframe([{"held out": LAB[s], "model": NAME[m],
                   "R²": round(ev["schemes"][s][m]["r2"], 2),
                   "mean |error| (log₁₀)": round(ev["schemes"][s][m]["mae_log10"], 2),
                   "within a factor 2": ev["schemes"][s][m]["within_factor_2"]}
                  for s in LAB for m in NAME], hide_index=True, width="stretch",
                 column_config={"within a factor 2": st.column_config.ProgressColumn(
                     "within a factor 2", min_value=0.0, max_value=1.0, format="percent")})
    st.markdown("**Unseen family, one at a time** (random forest)")
    st.dataframe([{"family held out": f, "measurements": v["n"], "R²": round(v["r2"], 2),
                   "mean |error| (log₁₀)": round(v["mae_log10"], 2),
                   "bias (log₁₀)": round(v["bias_log10"], 2)}
                  for f, v in ev["schemes"]["by_family"]["forest_per_family"].items()],
                 hide_index=True, width="stretch")
    st.caption(
        f"Interval: split-conformal on by-publication residuals; nominal "
        f"{iv['nominal']:.0%}, observed on held-out publications "
        f"{iv['coverage_held_out']:.1%} (by family: "
        + ", ".join(f"{k} {v:.0%}" for k, v in iv["coverage_by_family"].items())
        + "). Hyperparameters were fixed in advance and not tuned. Results "
        "recorded on 2026-11-21 in `results/`; `tests/test_performance.py` "
        "recomputes them. Details and limits: `docs/PERFORMANCE_MODEL.md`.")
    st.caption(f"{ev['data']['x_per_pass_above_1']} of {ev['data']['rows']} rows give "
               f"a per-pass value above 1 under the no-inert, 273.15 K assumptions, "
               f"so those assumptions do not hold for every row. All rows are kept.")
