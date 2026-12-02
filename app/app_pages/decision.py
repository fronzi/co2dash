"""Decision page: the answer, why, and what to do about it."""
import numpy as np
import streamlit as st

from co2dash.headroom import COULD_DECIDE, NOT_DECISIVE, ONLY_WITH_CAPEX, catalyst_headroom
from co2dash.recommend import recommend
import ui_charts as charts
import ui_common as ui
from ui_summary import render_scenario_summary

c = ui.ctx()
a, base, cp = c["assessment"], c["base"], c["carbon_price"]
k, be, pl = a.kpis, a.breakevens, a.plant
cp_t = cp * 1000

render_scenario_summary(c)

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
            st.metric("Chance it removes CO₂", f"{a.p_net_positive:.0%}",
                      help="P(net abatement > 0): the share of the Monte-Carlo "
                           "cases in which the route stores more CO₂ than it "
                           "emits. Read this first.")
            st.metric(f"Chance it costs under {cp_t:,.0f} $/t CO₂", f"{a.p_feasible:.0%}",
                      help="P(MAC < carbon price): the share of cases in which "
                           "the extra cost per tonne of CO₂ avoided is below "
                           "your carbon price.")
            st.metric("Abatement cost, median ($/t CO₂)", ui.usd_per_t(a.mac_median_per_t),
                      help="MAC, the marginal abatement cost: the extra cost over "
                           "the conventional product per tonne of CO₂ avoided. "
                           "Median over the cases that remove CO₂.")
        rng = (f"5th–95th percentile {a.mac_p05_per_t:,.0f} to {a.mac_p95_per_t:,.0f} $/t CO₂. "
               if np.isfinite(a.mac_median_per_t) else "")
        st.caption(f"{rng}{a.nonfinite_fraction:.1%} of the {a.n_mc:,} cases have no "
                   f"net abatement, so no abatement cost; they are excluded from "
                   f"the median and range but count against both probabilities. "
                   f"Uncertainty from: {a.distribution_basis}.")

# ------------------------------------------------------------ catalyst headroom
hr = catalyst_headroom(base, cp, current=a, n_mc=a.n_mc, seed=a.seed,
                       distributions=a.distributions)
st.session_state["headroom"] = hr
with st.container(border=True):
    st.subheader("Can a better catalyst change this decision?", anchor=False)
    if not hr.applicable:
        st.info(hr.reason, icon=":material/info:")
    else:
        sc, ideal, outer = hr.cases
        ANSWER = {COULD_DECIDE: ("Yes: the catalyst could decide", st.success),
                  ONLY_WITH_CAPEX: ("Not on its own: only with a much cheaper plant", st.warning),
                  NOT_DECISIVE: ("No: energy and prices decide, not the catalyst", st.warning)}
        head, box = ANSWER[hr.outcome]
        if hr.outcome == NOT_DECISIVE and sc.verdict == "Feasible":
            head, box = "Already feasible: a catalyst only widens the margin", st.success
        box(f"**{head}.** {hr.message}", icon=":material/biotech:")
        eq = hr.equilibrium
        if eq.get("available"):
            if eq["scenario_exceeds"]:
                st.error(f"**Your per-pass value ({eq['scenario_per_pass']:.1%} carbon to "
                         f"product) is above the equilibrium limit "
                         f"({eq['x_max']:.1%} at {eq['temperature_k']:.0f} K, "
                         f"{eq['pressure_bar']:.0f} bar).** No catalyst can do that in "
                         f"one pass under these conditions; check conversion, "
                         f"selectivity, temperature and pressure.",
                         icon=":material/thermostat:")
            st.caption(f"Equilibrium limit used for the perfect catalyst: "
                       f"**{eq['x_max']:.1%}** of the CO₂ to product per pass at "
                       f"{eq['temperature_k']:.0f} K and {eq['pressure_bar']:.0f} bar "
                       f"(ideal gas, H₂/CO₂ = {eq['h2_co2']:.0f}, {eq['case']}). "
                       f"Your scenario: {eq['scenario_per_pass']:.1%}."
                       + (" " + "; ".join(eq["warnings"]) + "." if eq["warnings"] else ""))
        elif eq:
            st.caption(eq["reason"])
        cut = 1.0 - ideal.lcop_usd_per_kg / sc.lcop_usd_per_kg if sc.lcop_usd_per_kg > 0 else 0.0
        with st.container(horizontal=True):
            st.metric("Verdict with a perfect catalyst", ideal.verdict, border=True,
                      help="Per-pass conversion 1, selectivity 1, no catalyst cost; "
                           "everything else as in your scenario.")
            st.metric("Most a catalyst can cut the cost", f"{cut:.0%}", border=True,
                      help=f"{sc.lcop_usd_per_kg:.3f} → {ideal.lcop_usd_per_kg:.3f} $/kg "
                           f"with a perfect catalyst.")
            st.metric("Abatement cost with a perfect catalyst ($/t CO₂)",
                      ui.usd_per_t(ideal.mac_median_per_t), border=True,
                      help=f"Median. Your carbon price: {cp_t:,.0f} $/t.")
            st.metric("Chance it removes CO₂ with a perfect catalyst",
                      f"{ideal.p_net_positive:.0%}", border=True,
                      delta=f"{(ideal.p_net_positive - sc.p_net_positive) * 100:+.0f} points")
        st.plotly_chart(charts.headroom_cost_bars(hr.cases, base.lcop_conventional),
                        config={"displayModeBar": False})
        st.caption("Cost of one kg of product, term by term. The catalyst acts on "
                   "catalyst replacement, on part of the hydrogen and CO₂ feed "
                   "(through the yield) and on recycle compression; the rest does "
                   "not depend on it.")
        if hr.outcome == COULD_DECIDE:
            st.markdown("**How far the catalyst must go** — one property at a time, "
                        "the others as in the scenario")
            st.dataframe([{"property": t["label"][0].upper() + t["label"][1:],
                           "now": f"{t['current']:,.3g}",
                           "needed": ("already met" if t["already_viable"] else
                                      f"{t['target']:,.3g}" if t["reachable"] else
                                      "not enough alone")}
                          for t in hr.catalyst_targets], hide_index=True, width="stretch")
            st.caption("A needed per-pass conversion must also be allowed by "
                       "chemical equilibrium at the loop temperature and pressure.")
        else:
            moves, covered = [], set()
            if ideal.breakeven_grid_intensity is not None and \
                    base.grid_intensity >= ideal.breakeven_grid_intensity:
                moves.append(f"electricity carbon intensity below "
                             f"**{ideal.breakeven_grid_intensity:.3f} kg CO₂/kWh** "
                             f"(now {base.grid_intensity:.3f})")
                covered.add("grid_intensity")
            if ideal.c_elec_for_carbon_price is not None and \
                    base.c_elec > ideal.c_elec_for_carbon_price:
                moves.append(f"electricity price below "
                             f"**{ideal.c_elec_for_carbon_price:.3f} $/kWh** "
                             f"(now {base.c_elec:.3f})")
                covered.add("c_elec")
            moves += [f"{t['label']}: {t['current']:,.3g} → **{t['target']:,.3g}**"
                      for t in hr.other_targets
                      if t["reachable"] and not t["already_viable"]
                      and t["field"] not in covered]
            if moves:
                st.markdown("**What would change it instead** (one input at a time, "
                            "even with a perfect catalyst):\n"
                            + "\n".join(f"- {m}" for m in moves))
        with st.expander("The three cases in numbers, and how the bound is built",
                         icon=":material/info:"):
            st.dataframe([{"case": cs.name, "verdict": cs.verdict,
                           "P(net abatement > 0)": f"{cs.p_net_positive:.0%}",
                           f"P(MAC < {cp_t:,.0f} $/t)": f"{cs.p_feasible:.0%}",
                           "MAC, median ($/t CO₂)": ui.usd_per_t(cs.mac_median_per_t),
                           "cost ($/kg)": f"{cs.lcop_usd_per_kg:.3f}",
                           "net abatement (kg CO₂/kg)": f"{cs.net_abatement_kg_per_kg:+.2f}",
                           "break-even grid (kg CO₂/kWh)": ui.opt(cs.breakeven_grid_intensity, "{:.3f}")}
                          for cs in hr.cases], hide_index=True, width="stretch")
            st.markdown("\n".join(f"- {s}" for s in hr.assumptions))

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
        st.caption("Each target is where the central estimate crosses the "
                   "threshold, so roughly a 50% chance, searched in 60 steps. "
                   "“Not enough alone”: this input cannot get there by itself; "
                   "two must move together (see the viability map under *Cost "
                   "and climate*).")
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
