"""Pilot data page: a laboratory's own catalyst measurements, checked against
equilibrium and run through the user's economic scenario."""
import os

import streamlit as st

from co2dash.decision import assess, distributions_for
from co2dash.descriptors import load_descriptor_table, oc22_dft_table_path
from co2dash.pilot import (PilotError, TEMPLATE_CSV, read_pilot_table, scenario_for,
                           summarise)
import ui_charts as charts
import ui_common as ui

c = ui.ctx()
base, cp, a = c["base"], c["carbon_price"], c["assessment"]
cp_t = cp * 1000

st.title("Pilot data")
st.caption("Your laboratory's measurements of oxide catalysts, checked against "
           "chemical equilibrium and run through the economic scenario of the "
           "sidebar. Nothing is fitted: each catalyst's measured conversion, "
           "selectivity and space-time yield replace the levers, the rest of "
           "your scenario stays.")

with st.container(horizontal=True):
    up = st.file_uploader("Measurements (.csv)", type=["csv"], key="pilot_up",
                          help="One row per measurement. Download the template "
                               "for the columns.")
    st.download_button("Download template (.csv)", TEMPLATE_CSV,
                       "pilot_measurements_template.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
EXAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                       "examples", "test_kit", "SYNTHETIC_pilot_measurements.csv")
use_example = False
if up is None:
    use_example = st.toggle("Use the bundled synthetic example", value=False,
                            key="pilot_example",
                            help="Eight invented rows that exercise every check "
                                 "on this page. Not a measurement.")
if up is None and not use_example:
    st.info("Upload a table of measurements. Required columns: catalyst_id, "
            "temperature_k, pressure_bar, h2_co2, co2_conversion, selectivity. "
            "Optional: formula (links to the OC22 table), dopant, "
            "ghsv_nl_h_gcat, sty_kg_kg_h, time_on_stream_h, replicate, source. "
            "A synthetic test file is in `examples/test_kit/`.",
            icon=":material/upload_file:")
    st.stop()

try:
    if up is not None:
        text = up.getvalue().decode("utf-8-sig")
    else:
        with open(EXAMPLE, encoding="utf-8") as fh:
            text = fh.read()
    rows, rejected, warns = read_pilot_table(text)
except (PilotError, UnicodeDecodeError) as exc:
    st.error(f"**The table was not used.** {exc}", icon=":material/error:")
    st.stop()
if any("SYNTHETIC" in r.source.upper() for r in rows):
    st.warning("**Synthetic test data.** This file exercises the software and "
               "says nothing about any real catalyst.", icon=":material/science_off:")
if rejected:
    with st.expander(f"{len(rejected)} row(s) left out", icon=":material/rule:",
                     expanded=True):
        st.dataframe([{"line": ln, "reason": why} for ln, why in rejected],
                     hide_index=True, width="stretch")
for w in warns:
    st.caption(f"Note: {w}.")
if not rows:
    st.stop()

summ = summarise(rows)
above = [s for s in summ if s.rows_above_equilibrium]
if above:
    st.error("**Measured above chemical equilibrium:** "
             + ", ".join(f"{s.catalyst_id} ({s.rows_above_equilibrium} row(s))" for s in above)
             + ". One pass cannot convert more than equilibrium allows: check the "
               "numbers, whether the reactor was at steady state, and whether the "
               "feed held anything besides CO₂ and H₂.", icon=":material/thermostat:")


@st.cache_data(show_spinner=False, max_entries=1)
def _oc22_formulas() -> dict:
    with open(oc22_dft_table_path(), encoding="utf-8") as fh:
        recs, _ = load_descriptor_table(fh.read())
    out = {}
    for r in recs:
        out.setdefault(r.formula, set()).add(r.descriptor)
    return {k: sorted(v) for k, v in out.items()}


oc22 = _oc22_formulas()

results = []
for s in summ:
    sc = scenario_for(base, s)
    asc = assess(sc, cp, distributions=distributions_for(sc), n_mc=10_000, seed=a.seed)
    results.append((s, asc))

st.subheader("Each catalyst in your scenario", anchor=False)
st.dataframe([{
    "catalyst": s.catalyst_id, "formula": s.formula or "—", "dopant": s.dopant or "—",
    "condition": f"{s.temperature_k:.0f} K, {s.pressure_bar:g} bar, H₂/CO₂ {s.h2_co2:g}",
    "rows used": f"{s.n_at_condition} of {s.n_rows}",
    "conversion": (f"{s.co2_conversion:.1%}" + (f" ± {s.co2_conversion_sd:.1%}"
                                                if s.co2_conversion_sd else "")),
    "selectivity": (f"{s.selectivity:.1%}" + (f" ± {s.selectivity_sd:.1%}"
                                              if s.selectivity_sd else "")),
    "per pass": f"{s.per_pass:.1%}",
    "equilibrium limit": ui.opt(s.equilibrium_limit, "{:.1%}"),
    "share of equilibrium": ui.opt(s.share_of_equilibrium, "{:.0%}"),
    "verdict": asc.verdict,
    f"P(MAC < {cp_t:,.0f} $/t)": f"{asc.p_feasible:.0%}",
    "MAC, median ($/t)": ui.usd_per_t(asc.mac_median_per_t),
    "OC22 descriptors": (", ".join(oc22[s.formula]) if s.formula in oc22 else
                         "formula not in OC22" if s.formula else "no formula given"),
} for s, asc in results], hide_index=True, width="stretch")
st.caption("Summary at the condition with the most rows for each catalyst; ± is "
           "the sample standard deviation over those rows (n ≥ 2). Other "
           "conditions are listed below, not averaged in. The verdict uses the "
           "generic what-if spreads around the measured values, not your "
           "measurement uncertainty. A laboratory per-pass value depends on "
           "space velocity and does not carry over to a plant loop.")

st.plotly_chart(charts.pilot_vs_equilibrium(
    [s.catalyst_id for s in summ], [s.per_pass for s in summ],
    [s.equilibrium_limit for s in summ]), config={"displayModeBar": False})
st.caption("How close each catalyst is to the most any catalyst could do at "
           "its own measurement condition (ideal gas, CO₂/H₂ feed). A large "
           "gap is room for catalyst improvement; whether that room matters "
           "economically is the question of the Decision page.")

hr = st.session_state.get("headroom")
if hr is not None and getattr(hr, "applicable", False):
    if hr.outcome == "not decisive":
        st.info("In the scenario of the sidebar no catalyst can change the "
                "decision (see the Decision page). These measurements still "
                "rank your catalysts, but improving them will not change "
                "whether the route is worth pursuing there.", icon=":material/biotech:")

drift = [s for s in summ if s.conversion_first_last_tos]
if drift:
    st.markdown("**Change with time on stream** (at the summary condition)")
    st.dataframe([{"catalyst": s.catalyst_id,
                   "first": f"{s.conversion_first_last_tos[1]:.1%} at {s.conversion_first_last_tos[0]:g} h",
                   "last": f"{s.conversion_first_last_tos[3]:.1%} at {s.conversion_first_last_tos[2]:g} h"}
                  for s in drift], hide_index=True, width="stretch")
    st.caption("Reported, not turned into a catalyst lifetime.")

with st.expander("All valid rows", icon=":material/table:"):
    st.dataframe([{"line": r.line, "catalyst": r.catalyst_id, "T (K)": r.temperature_k,
                   "P (bar)": r.pressure_bar, "H₂/CO₂": r.h2_co2,
                   "conversion": r.co2_conversion, "selectivity": r.selectivity,
                   "per pass": round(r.per_pass, 4),
                   "equilibrium": None if r.equilibrium_limit is None else round(r.equilibrium_limit, 4),
                   "GHSV (NL/h/g)": r.ghsv, "STY (kg/kg/h)": r.sty,
                   "time on stream (h)": r.tos_h, "flags": ", ".join(r.flags)}
                  for r in rows], hide_index=True, width="stretch")
st.session_state["pilot_rows"] = [{"catalyst": s.catalyst_id, "formula": s.formula,
                                   "dopant": s.dopant, "per_pass": s.per_pass,
                                   "equilibrium_limit": s.equilibrium_limit,
                                   "verdict": asc.verdict,
                                   "mac_median_per_t": asc.mac_median_per_t}
                                  for s, asc in results]
