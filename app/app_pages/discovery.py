"""Catalyst discovery page: from a DFT workbook to a cell voltage, to the next
calculation worth running, and to a check of the model's error bars."""
import io

import numpy as np
import streamlit as st

from co2dash import BayesianLinearSurrogate, calibrate_and_evaluate
from co2dash.chain import (ReferenceFrame, applicability_report, run_chain,
                           train_intermediate_models)
from co2dash.composition import ELEMENTS, Composition
from co2dash.hea import load_workbook
import ui_charts as charts
import ui_common as ui

c = ui.ctx()
base = c["base"]
dft_up = c["dft"]

if c["thermal"]:
    from co2dash.descriptors import (DescriptorError, TEMPLATE_CSV, builtin_table_path,
                                     by_surface, coverage, load_descriptor_table,
                                     window_rank)
    from co2dash.reactions import get_route

    REQUIRED = get_route("methanol_thermal").descriptors
    NAMES = {"dE_vacO": "removing one surface O", "dE_H": "adding H",
             "dE_OH": "adding OH", "dE_CO": "adding CO"}
    FLAG = {True: "inside", False: "extrapolation", None: "not assessed"}

    st.title("Oxide screening")
    st.caption("Surface descriptors of oxide catalysts, with where each value "
               "came from and whether a model was inside its training domain. "
               "Nothing is computed while you use this page: the values come from "
               "the built-in table or from the file you upload.")
    up = c["descriptors"]
    use_builtin = False
    if up is None:
        use_builtin = st.toggle(
            "Show the built-in table: 9 oxides computed with a public model",
            value=True, key="desc_builtin",
            help="Upload your own table in the sidebar (section 3) to replace it.")
    if up is None and not use_builtin:
        st.info("Upload a descriptor table (.csv) in the sidebar (section 3).",
                icon=":material/upload_file:")
        st.markdown(
            "One row per surface and descriptor, energies in eV. The route asks "
            "for: " + ", ".join(f"`{k}` ({NAMES[k]})" for k in REQUIRED) + ".\n\n"
            "- `origin`: `DFT`, `ML` or `LITERATURE`\n"
            "- `method`: functional and U, or model name, version and task\n"
            "- `source`: DOI, dataset id, or the file the value came from\n"
            "- `in_domain`: `yes`, `no`, or blank for not assessed")
        st.download_button("Download empty template (.csv)", TEMPLATE_CSV,
                           "oxide_descriptors_template.csv", "text/csv",
                           icon=":material/download:", on_click="ignore")
        st.stop()
    try:
        if up is not None:
            text, name = up.getvalue().decode("utf-8-sig"), up.name
        else:
            with open(builtin_table_path(), encoding="utf-8") as fh:
                text, name = fh.read(), "built-in table"
        records, warns = load_descriptor_table(text)
    except (DescriptorError, UnicodeDecodeError, OSError) as exc:
        st.error(f"**The descriptor table was not used.** {exc}",
                 icon=":material/error:")
        st.stop()
    if up is None:
        st.warning(
            "**Computed with a machine-learned potential, not with DFT, and not "
            "adsorption energies.** UMA-S-1.2.1 (task oc22), one clean facet per "
            "oxide. Each column is a total-energy difference with no gas-phase "
            "reference, so it is offset by an unknown constant: compare values "
            "down a column, never across columns, and never quote one as an "
            "adsorption or vacancy-formation energy. On OC22 materials the model "
            "had not seen, its error for these adsorbates is 0.14–0.23 eV on "
            "average with larger outliers (the `std` column). Removing an oxygen "
            "atom was not benchmarked at all. Adding these descriptors to the "
            "literature yield model did **not** improve it by the criteria fixed "
            "in advance. Details: `docs/OXIDE_DESCRIPTORS.md`.",
            icon=":material/warning:")
    for w in warns:
        st.warning(w, icon=":material/warning:")
    if "SYNTHETIC" in name.upper() or any("SYNTHETIC" in r.source.upper()
                                             for r in records):
        st.warning("**Synthetic test data.** This table exercises the software "
                   "and says nothing about any real surface.",
                   icon=":material/science_off:")

    surfaces = by_surface(records)
    cov = coverage(records, REQUIRED)
    with st.container(horizontal=True):
        st.metric("Surfaces", len(surfaces), border=True)
        st.metric("With all four descriptors", sum(r["complete"] for r in cov),
                  border=True)
        st.metric("Values that are extrapolations",
                  sum(r.in_domain is False for r in records), border=True)
        st.metric("Values with domain not assessed",
                  sum(r.in_domain is None for r in records), border=True)

    t_val, t_cov, t_rank = st.tabs(["Values", "Coverage", "Rank by your target windows"])
    with t_val:
        st.dataframe([{"surface": r.surface, "descriptor": r.descriptor,
                       "value (eV)": r.value_ev,
                       "std (eV)": r.std_ev, "origin": r.origin,
                       "training domain": FLAG[r.in_domain],
                       "method": r.method, "source": r.source} for r in records],
                     hide_index=True, width="stretch")
        st.caption("A blank std means none was supplied; none is invented. "
                   "“inside” is a statement about the adsorbate only (it is one "
                   "of the nine in OC22), not about this oxide or facet. “not "
                   "assessed” means no rule here can decide: that is the case "
                   "for removing an oxygen atom, which the benchmark does not "
                   "cover.")
    with t_cov:
        st.dataframe(cov, hide_index=True, width="stretch")
    with t_rank:
        st.markdown("**Your hypothesis, not a model.** Give the range you "
                    "believe a good catalyst has for one or more descriptors. "
                    "Surfaces are ordered by their largest distance from those "
                    "ranges.")
        present = sorted({r.descriptor for r in records})
        chosen = st.pills("Descriptors to use", present, selection_mode="multi",
                          default=[], key="win_desc")
        windows = {}
        for k in chosen or []:
            vals = [r.value_ev for r in records if r.descriptor == k]
            c1, c2 = st.columns(2)
            lo = c1.number_input(f"{k}: low (eV)", value=float(min(vals)), step=0.05,
                                 key=f"lo_{k}")
            hi = c2.number_input(f"{k}: high (eV)", value=float(max(vals)), step=0.05,
                                 key=f"hi_{k}")
            if hi < lo:
                st.warning(f"{k}: high is below low; this descriptor is ignored.")
            else:
                windows[k] = (lo, hi)
        if windows:
            st.dataframe(window_rank(records, windows), hide_index=True, width="stretch")
            st.caption("Score 0 means inside every range. A surface missing a "
                       "chosen descriptor is listed last and not scored. The "
                       "starting ranges are just the span of your data.")
        else:
            st.info("Choose at least one descriptor.", icon=":material/tune:")
    st.caption("This page does not change the verdict. No relation between these "
               "descriptors and conversion, selectivity or cost is built in: it "
               "would have to be calibrated on measured catalysts, and none has "
               "been.")
    st.stop()

st.title("Catalyst discovery")
st.caption("Links computed adsorption energies to the economics. A surrogate "
           "trained on YOUR workbook, at run time; nothing pre-trained is shipped.")

if dft_up is None:
    st.info("Upload a DFT workbook (.xlsx) in the sidebar (section 3) to use this "
            "page. Expected: one sheet per adsorbed intermediate (CO, CHO, COOH), "
            "columns `Labels`, site descriptors, `Eads (eV)`.",
            icon=":material/upload_file:")
    st.markdown(
        "- **Predict from composition** — alloy formula → adsorption energies → "
        "limiting potential → cell voltage, pushed to the decision.\n"
        "- **Next calculation** — which configuration the model is least sure about.\n"
        "- **Model reliability** — whether the model's error bars can be trusted.\n\n"
        "To try the interface without your own data, use "
        "`examples/test_kit/SYNTHETIC_HEA_workbook.xlsx`. It is **synthetic**: it "
        "tests the software and says nothing about chemistry.")
    st.stop()


@st.cache_data(show_spinner="Reading workbook", max_entries=4)
def _sheets(data: bytes):
    return load_workbook(data)


@st.cache_data(show_spinner=False, max_entries=8)
def _sheet_xy(data: bytes, sheet: str):
    """One sheet as (X, y): site descriptors and adsorption energy (eV)."""
    import pandas as pd
    df = pd.read_excel(io.BytesIO(data), sheet_name=sheet)
    target = "Eads (eV)" if "Eads (eV)" in df.columns else df.columns[-1]
    feats = [col for col in df.columns if col not in ("Labels", target)]
    X = df[feats].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    y = pd.to_numeric(df[target], errors="coerce").to_numpy(float)
    m = np.isfinite(X).all(axis=1) & np.isfinite(y)
    return X[m], y[m], [f"row {i + 2}" for i in np.flatnonzero(m)], int((~m).sum())


data = dft_up.getvalue()
try:
    wb = _sheets(data)
    with io.BytesIO(data) as _b:
        import pandas as _pd
        sheet_names = [s for s in _pd.ExcelFile(_b).sheet_names if not s.startswith("_")]
except Exception as exc:                       # unreadable upload: say so, stop
    st.error(f"**The workbook could not be read.** {exc}", icon=":material/error:")
    st.stop()

if any("SYNTHETIC" in s.upper() for s in _pd.ExcelFile(io.BytesIO(data)).sheet_names) \
        or "SYNTHETIC" in dft_up.name.upper():
    st.warning("**Synthetic demonstration workbook.** Its adsorption energies come "
               "from a toy function, not from DFT. Every number on this page is a "
               "software demonstration, not a chemical result.",
               icon=":material/science_off:")

t_pred, t_next, t_rel = st.tabs(["Predict from composition", "Next calculation",
                                 "Model reliability"])

# ----------------------------------------------------------------- prediction
with t_pred:
    st.caption("Trained per intermediate on: "
               + ", ".join(f"*{k} (n = {len(v)})" for k, v in sorted(wb.items()))
               + ". Bayesian linear model, hyperparameters by evidence maximisation.")
    models = train_intermediate_models(wb)
    appl = applicability_report(models)
    gaps = {k: v["missing_site1"] for k, v in appl.items() if v["missing_site1"]}
    with st.expander("What this workbook can support", expanded=bool(gaps)):
        st.dataframe(
            [{"intermediate": f"*{k}", "configurations": v["n_train"],
              "adsorption-site elements covered": ", ".join(v["site1_support"]),
              "not covered": ", ".join(v["missing_site1"]) or "—",
              "spread of E_ads (eV)": round(v["train_sd_eV"], 3)}
             for k, v in appl.items()], hide_index=True, width="stretch")
        if gaps:
            st.warning(
                "The sheets do not cover the same adsorption-site elements. A "
                "prediction for a composition with an uncovered element is an "
                "extrapolation, and the model's own error bar does not show it. "
                "Affected: " + "; ".join(f"*{k} lacks {', '.join(v)}"
                                         for k, v in gaps.items()),
                icon=":material/warning:")

    with st.form("chain_form"):
        f1, f2, f3 = st.columns([2, 1, 1])
        comp_text = f1.text_input("Alloy composition", value="FeCoNiCuMo",
                                  help="FeCoNiCuMo (equimolar) or Fe0.4Co0.2Ni0.2Cu0.1Mo0.1")
        site1 = f2.selectbox("Adsorption-site element", ["(sampled)"] + ELEMENTS)
        n_cfg = f3.number_input("Configurations sampled", 100, 2000, 500, 100)
        mode = st.segmented_control(
            "Energy reference", ["relative", "anchored", "absolute"], default="relative",
            help="relative: ranking only, no absolute potential, needs nothing. "
                 "anchored: one configuration with a known limiting potential. "
                 "absolute: your own gas-phase total energies.")
        st.caption("Fill only the block for the reference you chose.")
        a1, a2, a3 = st.columns(3)
        e_anchor = a1.number_input("Anchored: E_ads(*COOH) of the anchor (eV)",
                                   value=-0.90, step=0.01, format="%.3f")
        u_anchor = a2.number_input("Anchored: its known U_L (V vs RHE)",
                                   value=-0.45, step=0.01, format="%.3f")
        src = a3.text_input("Anchored: source of that U_L (citation)")
        g1, g2, g3, g4 = st.columns(4)
        gas = {"CO2": g1.number_input("Absolute: E(CO₂) (eV)", value=0.0, format="%.4f"),
               "H2": g2.number_input("Absolute: E(H₂) (eV)", value=0.0, format="%.4f"),
               "H2O": g3.number_input("Absolute: E(H₂O) (eV)", value=0.0, format="%.4f")}
        e_co = g4.number_input("Absolute: E(CO) (eV), optional", value=0.0, format="%.4f",
                               help="Enables the product-desorption test. Leave 0 to skip.")
        st.caption("Absolute energies must come from the same code, functional, "
                   "pseudopotentials and cutoff as the slabs. The anchor defaults "
                   "above are placeholders, not data.")
        go = st.form_submit_button("Predict", type="primary", icon=":material/play_arrow:")

    if go:
        frame, comp, err = None, None, None
        try:
            comp = Composition.from_string(comp_text)
            if mode == "anchored":
                frame = ReferenceFrame(mode="anchored", anchor_energies={"COOH": e_anchor},
                                       anchor_U_L=u_anchor, anchor_source=src)
            elif mode == "absolute":
                if any(v == 0.0 for v in gas.values()):
                    raise ValueError("absolute mode needs non-zero E(CO₂), E(H₂) and "
                                     "E(H₂O) from your own calculations")
                rwgs = (e_co + gas["H2O"] - gas["CO2"] - gas["H2"]) if e_co != 0.0 else None
                frame = ReferenceFrame(mode="absolute", gas_energies=gas,
                                       gas_formation_energy=rwgs)
            res = run_chain(comp, models, base, frame, n_samples=int(n_cfg),
                            fixed_site1=None if site1 == "(sampled)" else site1)
        except (ValueError, KeyError) as exc:
            err = str(exc)
        if err:
            st.session_state.pop("chain_result", None)
            st.error(f"**Not computed.** {err}", icon=":material/error:")
        else:
            st.session_state["chain_result"] = {"res": res, "mode": mode or "relative",
                                                "label": comp.label(), "file": dft_up.name}
            if res.v_cell is not None:
                st.session_state["chain_v_cell"] = res.v_cell
                st.session_state["chain_label"] = f"{comp.label()}, {mode}"
                st.session_state["chain_unsourced_anchor"] = (
                    mode == "anchored" and not src.strip())
            st.rerun()          # so the verdict above reflects the new voltage

    out = st.session_state.get("chain_result")
    if out and out["file"] == dft_up.name:
        res = out["res"]
        st.markdown(f"**Result for {out['label']}** · reference: {out['mode']}")
        with st.container(horizontal=True):
            for sp, p in sorted(res.predictions.items()):
                with st.container(border=True):
                    st.metric(f"E_ads *{sp} (eV)", f"{p.mean:.3f}",
                              help="Mean over the sampled site configurations.")
                    st.caption(f"configurational ±{p.configurational_sd:.3f} · "
                               f"model ±{p.model_sd:.3f} eV")
                    if p.warning() and p.in_domain_mean is not None:
                        st.caption(f"in-domain only "
                                   f"({1 - p.out_of_domain_fraction:.0%} of configurations): "
                                   f"{p.in_domain_mean:.3f} ± {p.in_domain_sd:.3f} eV")
        for w in res.warnings:
            st.error(w, icon=":material/report:")
        if res.v_cell is not None:
            with st.container(horizontal=True):
                st.metric("Limiting potential U_L (V vs RHE)", f"{res.U_L:+.3f}", border=True)
                st.metric("Potential-determining step", res.pds, border=True)
                st.metric("Cell voltage (V)", f"{res.v_cell:.2f}", border=True,
                          help=f"V_baseline 2.0 V + overpotential; ±{res.v_cell_sd:.3f} V "
                               f"from the surrogate. V_baseline is an adjustable "
                               f"assumption, not a cell model.")
            st.success("This cell voltage now drives the decision on every page.",
                       icon=":material/link:")
        else:
            st.info("No cell voltage was derived, so the decision keeps your "
                    "assumed voltage. "
                    + ("In relative mode only a ranking score is available."
                       if out["mode"] == "relative" else "See the messages above."),
                    icon=":material/info:")
            if res.relative_score is not None:
                st.metric("Relative activity score (eV, higher = more active)",
                          f"{res.relative_score:+.3f}", border=True)
        with st.expander("Notes on how this was derived"):
            for n in res.provenance.notes:
                st.markdown(f"- {n}")
    if st.session_state.get("chain_v_cell") is not None:
        if st.button("Remove the model-derived voltage (back to the assumed one)",
                     icon=":material/undo:"):
            for key in ("chain_v_cell", "chain_label", "chain_unsourced_anchor",
                        "chain_result"):
                st.session_state.pop(key, None)
            st.rerun()

# -------------------------------------------------------- shared sheet picker
species_sheets = [s for s in sheet_names if s.strip() in ("CO", "CHO", "COOH")] or sheet_names

with t_next:
    st.markdown("**Which configuration is the model least sure about?**")
    sheet = st.selectbox("Adsorbed intermediate", species_sheets, key="next_sheet",
                         format_func=lambda s: f"*{s}")
    X, yv, labels, dropped = _sheet_xy(data, sheet)
    Xk = X[:, X.std(0) > 1e-9]
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(yv))
    ntr = max(20, int(0.6 * len(yv)))
    tr, pool = idx[:ntr], idx[ntr:]
    if len(pool) == 0:
        st.warning("Too few rows to hold any out.")
    else:
        surr = BayesianLinearSurrogate().fit_evidence(Xk[tr], yv[tr])
        mean, sd = surr.predict(Xk[pool])
        order = np.argsort(-sd)[:15]
        st.dataframe({
            "configuration (workbook row)": [labels[pool[i]] for i in order],
            f"predicted E_ads *{sheet} (eV)": np.round(mean[order], 3),
            "predictive sd (eV)": np.round(sd[order], 3),
        }, hide_index=True, width="stretch")
        st.caption(
            f"Trained on {len(tr)} configurations (random 60%, seed 0), "
            f"{len(pool)} held out and ranked by predictive standard deviation; "
            f"top 15 shown. {dropped} row(s) with non-numeric values were dropped. "
            f"**Demonstration of the loop:** the held-out rows already have a DFT "
            f"answer in this file, so this does not recommend unknown materials, "
            f"and ranking by predictive spread is not the value-of-information "
            f"criterion in `co2dash.active_learning`.")

with t_rel:
    st.markdown("**Can the model's error bars be trusted?**")
    sheet = st.selectbox("Adsorbed intermediate", species_sheets, key="rel_sheet",
                         format_func=lambda s: f"*{s}")
    X, yv, labels, dropped = _sheet_xy(data, sheet)
    Xk = X[:, X.std(0) > 1e-9]
    try:
        rep = calibrate_and_evaluate(
            Xk, yv,
            surrogate_factory=lambda Xt, yt: BayesianLinearSurrogate().fit_evidence(Xt, yt),
            alpha=0.1, seed=0)
    except Exception as exc:
        rep = None
        st.warning(f"Not computed: {exc}", icon=":material/block:")
    if rep is not None:
        lv = list(rep.levels)
        c1, c2 = st.columns([2, 1])
        with c1:
            st.plotly_chart(charts.reliability_diagram(
                lv, [rep.coverage_before[l] for l in lv],
                [rep.coverage_after[l] for l in lv]), width="stretch")
        with c2:
            st.metric("Temperature scale s", f"{rep.temperature_s:.2f}", border=True,
                      help="Factor applied to the model's standard deviation. Above 1: "
                           "the model was over-confident. Near 1: nothing to correct.")
            st.metric("Miscalibration area", f"{rep.miscal_after:.3f}", border=True,
                      delta=f"{rep.miscal_after - rep.miscal_before:+.3f} after calibration",
                      delta_color="inverse")
        st.caption(
            f"*{sheet}, n = {rep.n_train} train / {rep.n_cal} calibration / "
            f"{rep.n_test} test (random split, seed 0). Coverage is measured on the "
            f"test part only. On the dotted line: calibrated; below: over-confident. "
            f"A random split assumes the rows are independent; configurations that "
            f"share a parent structure would make this optimistic, and transfer to "
            f"new chemistries is not tested here.")
