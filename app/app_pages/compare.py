"""Compare page: several options under one carbon price."""
import csv
import io

import streamlit as st

from co2dash import compare, distributions_for, region_sweep
from co2dash.intake import ingest_table, map_columns
from co2dash.recommend import recommend
import ui_charts as charts
import ui_common as ui

c = ui.ctx()
a, base, cp, registry = c["assessment"], c["base"], c["carbon_price"], c["registry"]
cp_t = cp * 1000


def _to_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


PROB = {"P(net > 0)": st.column_config.ProgressColumn(
            "P(net > 0)", min_value=0.0, max_value=1.0, format="percent"),
        "P(MAC < price)": st.column_config.ProgressColumn(
            "P(MAC < price)", min_value=0.0, max_value=1.0, format="percent")}

st.title("Compare options")
st.caption(f"Every option is judged against the same carbon price "
           f"({cp_t:,.0f} $/t CO₂) and ranked by the decision: verdict first, "
           f"then P(MAC < price), then P(net > 0).")

t_saved, t_region, t_meas = st.tabs(["Saved scenarios", "Grid regions", "Measured catalysts"])

# ------------------------------------------------------------ saved scenarios
with t_saved:
    st.markdown("**Build a shortlist.** Set up a scenario in the sidebar, save "
                "it here, change the sidebar, save again.")
    saved = st.session_state.setdefault("saved", [])
    with st.form("save_form", border=False):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            name = st.text_input("Name for the current scenario",
                                 value=f"Option {len(saved) + 1}", max_chars=60)
            add = st.form_submit_button("Save current scenario", icon=":material/add:")
    if add:
        if any(n == name for n, _, _ in saved):
            st.warning(f"“{name}” already exists. Choose another name.")
        else:
            saved.append((name, base, registry))
            st.rerun()
    if not saved:
        st.info("Nothing saved yet. Saved scenarios live in this browser "
                "session only; export the table to keep it.", icon=":material/info:")
    else:
        rows = compare([("Current (sidebar)", base, registry)] + saved, cp)
        st.dataframe(rows, hide_index=True, width="stretch", column_config=PROB)
        st.caption("MAC is blank where net abatement is not positive. "
                   "Probabilities built on data tiers and on generic spreads "
                   "(last column) are only roughly comparable. 20,000 draws, seed 0.")
        with st.container(horizontal=True):
            st.download_button("Download table (.csv)", _to_csv(rows),
                               "co2dash_comparison.csv", "text/csv",
                               icon=":material/download:", on_click="ignore")
            if st.button("Clear saved scenarios", icon=":material/delete:"):
                st.session_state["saved"] = []
                st.rerun()
        st.session_state["compare_rows"] = rows

# --------------------------------------------------------------- grid regions
with t_region:
    st.markdown("**Where would this route remove CO₂?** The current scenario on "
                "each grid profile.")
    rows = region_sweep(base, cp, registry=registry)
    st.plotly_chart(charts.region_bars([r["region"] for r in rows],
                                       [r["net abatement (kg CO2/kg)"] for r in rows]),
                    width="stretch")
    st.dataframe(rows, hide_index=True, width="stretch", column_config=PROB)
    st.caption(
        f"Only the grid carbon intensity changes between rows; the electricity "
        f"price stays at {base.c_elec:.3f} $/kWh everywhere, because the profiles "
        f"carry no price. So this shows where the route is climate-positive, not "
        f"what it would cost there. Intensities are 2024 annual averages from "
        f"the sources in the last column (static, not re-checked by the app); "
        f"hourly or contracted supply can differ substantially.")
    st.download_button("Download table (.csv)", _to_csv(rows),
                       "co2dash_regions.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
    st.session_state["region_rows"] = rows

# --------------------------------------------------------- measured catalysts
with t_meas:
    st.markdown("**Your measured catalysts, in economic terms**")
    ud = c["csv"]
    if c["thermal"]:
        st.info("For thermal methanol, upload your laboratory's measurements "
                "on the *Pilot data* page: each catalyst is checked against "
                "equilibrium and run through this scenario there. For methane "
                "and CO, enter each catalyst's conversion, selectivity and "
                "space-time yield in the sidebar and save it under *Saved "
                "scenarios*.", icon=":material/info:")
    elif ud is None:
        st.info("Upload a measurements .csv in the sidebar (section 3). One row "
                "per catalyst.", icon=":material/upload_file:")
        st.code("material,product,FE (%),cell voltage,current density\n"
                "Ag-foam,CO,92,3.2,250\nAg-NP,CO,88,3.1,180\nCu-oxide,CO,74,3.6,120",
                language="text")
        st.caption("Recognised columns: material, product, FE (fraction or %), "
                   "cell voltage (V or mV), current density (mA/cm²), electricity "
                   "price, grid intensity, CAPEX, conventional price, release "
                   "fraction. Anything not measured is filled from the current "
                   "scenario file, or from sourced defaults, and labelled.")
    else:
        try:
            text = ud.getvalue().decode("utf-8-sig")
            headers = next(csv.reader(io.StringIO(text)))
        except (UnicodeDecodeError, StopIteration, csv.Error) as exc:
            st.error(f"The file could not be read as UTF-8 CSV ({exc}).",
                     icon=":material/error:")
            st.stop()
        mapping, unknown = map_columns(headers)
        st.markdown("Recognised columns: "
                    + (", ".join(f"`{h}` → {v}" for h, v in mapping.items()) or "none"))
        if unknown:
            st.caption(f"Ignored: {', '.join(unknown)}")
        if "product" in mapping.values():
            default_rxn = "co"      # unused: every row carries its own product
        else:
            st.warning("No `product` column, so one reaction must be assumed for "
                       "every row. It sets electrons per molecule, molar mass and "
                       "kg CO₂ per kg, and can change the sign of the result. Add "
                       "a `product` column to remove the guess.",
                       icon=":material/warning:")
            default_rxn = st.selectbox("Product assumed for every row",
                                       ["co", "methanol", "formate"], key="ud_rxn")
        results = ingest_table(text, default_rxn,
                               base=base if registry is not None else None)
        if not results:
            st.warning("The file has a header but no data rows.")
            st.stop()
        st.caption("Unmeasured inputs come from "
                   + ("the loaded scenario file." if registry is not None else
                      "generic sourced defaults — load a scenario file to use "
                      "your own plant and grid instead."))
        names = [f"{r.material_id or '(unnamed)'} · row {i + 1}"
                 for i, r in enumerate(results)]
        good = [(n, r.scenario, None) for n, r in zip(names, results) if r.ok]
        bad = [(n, r) for n, r in zip(names, results) if not r.ok]
        if good:
            rows = compare(good, cp)
            flags = {n: len(r.warnings) for n, r in zip(names, results)}
            for r in rows:
                r["flags"] = flags[r["option"]]
            st.dataframe(rows, hide_index=True, width="stretch", column_config=PROB)
            st.download_button("Download table (.csv)", _to_csv(rows),
                               "co2dash_measured.csv", "text/csv",
                               icon=":material/download:", on_click="ignore")
            st.session_state["measured_rows"] = rows
        for n, r in bad:
            st.error(f"**{n} was not evaluated.** " + " ".join(r.errors),
                     icon=":material/error:")
        st.caption("Uncertainty here is the generic what-if band around each "
                   "row's values, not your measurement error. Rows with errors "
                   "are excluded, never repaired.")

        idx = names.index(st.selectbox("Inspect a row", names, key="ud_row"))
        res = results[idx]
        for w in res.warnings:
            st.warning(w, icon=":material/flag:")
        with st.expander("Where each input of this row came from"):
            st.dataframe([{"input": f, "origin": v} for f, v in res.provenance.items()],
                         hide_index=True, width="stretch")
        if res.ok and st.button(f"Recommend next steps for {names[idx]}",
                                icon=":material/explore:", key="ud_rec"):
            with st.spinner("Running sensitivity analysis"):
                rec = recommend(res.scenario, cp, n_mc=20_000, subject=names[idx],
                                distributions=distributions_for(res.scenario))
            for s in rec.steps:
                st.markdown(f"- {s}")
