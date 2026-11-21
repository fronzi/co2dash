"""Decision page: the answer, why, and what to do about it."""
import numpy as np
import streamlit as st

from co2dash.recommend import recommend
import ui_common as ui

c = ui.ctx()
a, base, cp = c["assessment"], c["base"], c["carbon_price"]
k, be, pl = a.kpis, a.breakevens, a.plant
cp_t = cp * 1000

st.title("Should this route be pursued?")
st.caption("One CO₂-utilisation route, judged on climate benefit first and cost "
           "second, with the uncertainty of its inputs carried through.")

# ------------------------------------------------------------------- verdict
with st.container(border=True):
    left, right = st.columns([2, 3], vertical_alignment="center")
    with left:
        st.subheader(a.verdict, anchor=False)
        st.write(ui.VERDICT_MEANING[a.verdict])
    with right:
        with st.container(horizontal=True):
            st.metric("P(net abatement > 0)", f"{a.p_net_positive:.0%}",
                      help="Share of Monte-Carlo cases in which the route stores "
                           "more CO₂ than it emits. Read this first.")
            st.metric(f"P(MAC < {cp_t:,.0f} $/t)", f"{a.p_feasible:.0%}",
                      help="Share of cases in which the cost per tonne of CO₂ "
                           "avoided is below your carbon price.")
            st.metric("MAC, median ($/t CO₂)", ui.usd_per_t(a.mac_median_per_t),
                      help="Median over the cases with positive net abatement only.")
        rng = (f"5th–95th percentile {a.mac_p05_per_t:,.0f} to {a.mac_p95_per_t:,.0f} $/t CO₂. "
               if np.isfinite(a.mac_median_per_t) else "")
        st.caption(f"{rng}{a.nonfinite_fraction:.1%} of the {a.n_mc:,} cases have no "
                   f"net abatement, so no abatement cost; they are excluded from "
                   f"the median and range but count against both probabilities. "
                   f"Uncertainty from: {a.distribution_basis}.")

if a.distribution_basis != "data tiers":
    band = ("conversion ±0.03, selectivity ±0.05, space-time yield, electricity "
            "and hydrogen price and CAPEX lognormal, electrolysis electricity "
            "±5%, grid ±0.03 kg/kWh" if c["thermal"] else
            "FE ±0.10, voltage ±0.3 V, electricity price and CAPEX lognormal, "
            "grid ±0.03 kg/kWh")
    st.info("The spread behind these probabilities is a generic what-if band "
            f"({band}), not your measured uncertainty. Load a scenario "
            "file with a tier and source per value for a defensible result.",
            icon=":material/info:")

net = k["net_abatement_kg_per_kg"]
if a.verdict == "Not climate-positive":
    msg = (f"At the central inputs the route changes emissions by **{-net:+.2f} kg "
           f"CO₂ per kg of product** (it emits more than it stores), because it "
           f"uses {k['e_elec_kwh_per_kg']:.1f} kWh/kg. ")
    if be["grid_intensity"] is not None:
        msg += (f"The electricity is at {base.grid_intensity:.3f} kg CO₂/kWh and "
                f"must be below **{be['grid_intensity']:.3f}** for any net removal. ")
    else:
        msg += ("No grid intensity fixes this: the stored CO₂ is already smaller "
                "than the capture and process emissions. ")
    remedy = ("Cleaner electricity for the electrolyser, lower-carbon hydrogen, a "
              "more efficient electrolyser or a durable use of the product (lower "
              "φ) are the remedies; cost comes after." if c["thermal"] else
              "Cleaner electricity, lower voltage, higher FE or a product "
              "needing fewer electrons are the remedies; cost comes after.")
    st.warning(msg + remedy,
               icon=":material/warning:")

ui.provenance_note(c)

# ---------------------------------------------------------------------- KPIs
st.subheader("At the central inputs", anchor=False)
with st.container(horizontal=True):
    st.metric("Levelised cost ($/kg)", f"{k['lcop_usd_per_kg']:.2f}", border=True,
              delta=f"{be['green_premium']:+.2f} vs conventional",
              delta_color="inverse",
              help=f"Conventional product price entered: {base.lcop_conventional:.2f} $/kg.")
    st.metric("Electricity use (kWh/kg)", f"{k['e_elec_kwh_per_kg']:.1f}", border=True,
              help=("Compression "
                    f"{k['e_compression_feed_kwh_per_kg'] + k['e_compression_recycle_kwh_per_kg']:.2f}"
                    f", on-site hydrogen {k['e_h2_onsite_kwh_per_kg']:.1f}, other "
                    f"{base.e_elec_other:.2f} kWh/kg.") if c["thermal"] else None)
    if c["thermal"]:
        st.metric("Overall yield", f"{k['overall_yield']:.1%}", border=True,
                  help=f"Of the loop, from {k['carbon_per_pass']:.1%} carbon to "
                       f"product per pass and the purge. An upper bound: one "
                       f"purge only. {k['recycle_mol_per_mol_product']:.0f} mol of "
                       f"gas recycled per mol of product.")
        st.metric("H₂ fed (kg/kg)", f"{k['h2_feed_kg_per_kg']:.3f}", border=True,
                  help=f"Stoichiometric {base.m_h2:.3f} divided by the overall yield.")
    st.metric("Net abatement (kg CO₂/kg)", f"{net:+.2f}", border=True,
              help="Stored CO₂ after end-of-life release, minus electricity, "
                   "capture and process emissions. Must be positive.")
    st.metric("Abatement cost ($/t CO₂)", ui.usd_per_t(k["mac_usd_per_tonne_co2"]),
              border=True,
              help="Cost premium over the conventional product per tonne of CO₂ "
                   "avoided. Not defined when net abatement is not positive.")
    st.metric("Break-even grid (kg CO₂/kWh)",
              ui.opt(be["grid_intensity"], "{:.3f}"), border=True,
              delta=(f"{be['grid_intensity'] - base.grid_intensity:+.3f} headroom"
                     if be["grid_intensity"] is not None else None),
              help="Electricity carbon intensity at which net abatement is zero. "
                   "Your grid must be below it.")

# ------------------------------------------------------ targets + thresholds
col1, col2 = st.columns(2)
with col1:
    with st.container(border=True):
        st.markdown("**Research targets — one lever at a time**")
        st.caption(f"The value each lever must reach, the others unchanged, for "
                   f"net removal with abatement cost below {cp_t:,.0f} $/t CO₂.")
        rows = []
        for t in a.targets:
            # CAPEX is shown in M$ so it reads as a number, not as 5e+07
            scale, label = ((1e-6, "CAPEX (M$)") if t.field == "capex_total"
                            else (1.0, t.label[0].upper() + t.label[1:]))
            if t.already_viable:
                need = "already met"
            elif t.reachable:
                need = f"{t.target * scale:,.3g}"
            else:
                need = "not enough alone"
            rows.append({"lever": label, "now": f"{t.current * scale:,.3g}",
                         "needed": need})
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("Central-estimate crossings (about a 50% chance), found on a "
                   "60-point sweep. “Not enough alone” means two levers must move "
                   "together — see the viability map under *Cost and climate*.")
with col2:
    with st.container(border=True):
        st.markdown("**Economic thresholds**")
        st.caption("Each is the value of one input with the others unchanged.")
        st.dataframe([
            {"threshold": "Carbon price for break-even ($/t CO₂)",
             "value": ui.opt(be["carbon_price"] * 1000 if be["carbon_price"] is not None else None,
                             "{:,.0f}", "not defined"),
             "your input": f"{cp_t:,.0f}"},
            {"threshold": "Electricity price for that carbon price ($/kWh)",
             "value": ui.opt(be["c_elec_for_carbon_price"], "{:.3f}"),
             "your input": f"{base.c_elec:.3f}"},
            {"threshold": "Electricity price for cost parity ($/kWh)",
             "value": ui.opt(be["c_elec_for_parity"], "{:.3f}"),
             "your input": f"{base.c_elec:.3f}"},
            {"threshold": "Cost premium over conventional (%)",
             "value": ui.opt(be["green_premium_fraction"] * 100
                             if be["green_premium_fraction"] is not None else None, "{:+.0f}"),
             "your input": "—"},
        ], hide_index=True, width="stretch")
        st.caption("“none” means no positive value of that input reaches the "
                   "threshold.")

# --------------------------------------------------------------- plant scale
with st.container(border=True):
    st.markdown(f"**At the plant scale you entered — "
                f"{pl['product_t_per_yr']:,.0f} t of product per year**")
    with st.container(horizontal=True):
        st.metric("Net CO₂ abated (t/yr)", f"{pl['net_abatement_t_per_yr']:,.0f}")
        st.metric("CO₂ fed (t/yr)", f"{pl['co2_feed_t_per_yr']:,.0f}")
        st.metric("Electricity (GWh/yr)", f"{pl['electricity_GWh_per_yr']:,.0f}",
                  help=f"Annual mean {pl['mean_power_MW']:,.1f} MW. Not a nameplate "
                       f"rating: the capacity factor is not modelled.")
        st.metric("Cost premium (M$/yr)", f"{pl['cost_premium_usd_per_yr'] / 1e6:+,.1f}",
                  help="(Levelised cost − conventional price) × annual production. "
                       "The support the plant would need each year to match the "
                       "incumbent.")
    st.caption("Central inputs multiplied by annual production. What a funder, a "
               "utility or a site planner would ask about first.")

# ------------------------------------------------------------- recommendation
with st.container(border=True):
    st.markdown("**Recommended next steps**")
    st.caption("Adds a global sensitivity analysis to separate what to engineer "
               "(the dominant controllable lever) from what to measure (the "
               "input whose uncertainty widens the answer most).")
    if st.button("Analyse", icon=":material/explore:", key="rec_btn"):
        with st.spinner("Running sensitivity analysis"):
            rec = recommend(base, cp, n_mc=20_000, subject=c["label"],
                            distributions=a.distributions)
        st.session_state["rec"] = {"for": a.to_dict(), "steps": rec.steps}
    saved = st.session_state.get("rec")
    if saved:
        if saved["for"] != a.to_dict():
            st.warning("The inputs changed since this was computed. Press "
                       "Analyse again; the text below describes the previous "
                       "scenario.", icon=":material/history:")
        for s in saved["steps"]:
            st.markdown(f"- {s}")
