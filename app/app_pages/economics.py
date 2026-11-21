"""Cost and climate page: where the cost comes from, how uncertain the answer
is, where the viable region lies, and which input drives it."""
import numpy as np
import streamlit as st

from co2dash import feasibility_envelope, sobol_indices
from co2dash.recommend import _LABEL, _bounds_from_distributions
import ui_charts as charts
import ui_common as ui

c = ui.ctx()
a, base, cp, registry = c["assessment"], c["base"], c["carbon_price"], c["registry"]
cp_t = cp * 1000

st.title("Cost and climate")
ui.provenance_note(c)

t_cost, t_map, t_sens, t_prov = st.tabs(
    ["Cost and uncertainty", "Viability map", "What drives the answer", "Inputs and sources"])

with t_cost:
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Cost build-up of one kg of product**")
        st.plotly_chart(charts.cost_waterfall_terms(a.costs), width="stretch")
        st.caption(f"Computed at the central inputs. Conventional product price "
                   f"entered: {base.lcop_conventional:.2f} $/kg. Capital is "
                   f"annualised with a capital-recovery factor "
                   f"({base.disc_rate:.1%}, {base.lifetime_yr:.0f} yr); no tax or "
                   f"depreciation.")
    with c2:
        st.markdown("**Distribution of the abatement cost**")
        mac = a.mc_samples["mac"]
        if np.isfinite(mac).any():
            st.plotly_chart(
                charts.mac_distribution(mac, cp, a.mac_p05_per_t / 1000,
                                        a.mac_median_per_t / 1000, a.mac_p95_per_t / 1000,
                                        scale=1000.0, unit="$/t CO₂"),
                width="stretch")
            st.caption(
                f"Monte-Carlo, {a.n_mc:,} draws, seed {a.seed}; uncertainty from "
                f"{a.distribution_basis}. Shaded: below the carbon price. "
                f"{a.nonfinite_fraction:.1%} of draws have no net abatement and "
                f"are not in the histogram. Draws above the 99th percentile are "
                f"stacked in the last bin. A negative cost means the route is "
                f"cheaper than the conventional product.")
        else:
            st.warning("No draw has positive net abatement, so there is no "
                       "abatement-cost distribution to show.", icon=":material/block:")
    with st.expander("Distributions sampled"):
        st.dataframe(
            [{"input": _LABEL.get(f, f), "distribution": d[0],
              "parameter 1": f"{d[1]:.4g}", "parameter 2": f"{d[2]:.4g}"}
             for f, d in a.distributions.items()], hide_index=True, width="stretch")
        st.caption("normal: mean, standard deviation · lognormal: median, "
                   "geometric standard deviation · uniform: low, high. Inputs not "
                   "listed are held at their central value.")

with t_map:
    st.markdown("**Where is the route viable?** Two levers swept, the others at "
                "their central values.")
    if c["thermal"]:
        AX = {"CO₂ conversion per pass (fraction)": ("co2_conversion", 0.03, 0.6),
              "Selectivity (fraction)": ("selectivity", 0.3, 1.0),
              "Electricity price ($/kWh)": ("c_elec", 0.005, 0.18),
              "Grid intensity (kg CO₂/kWh)": ("grid_intensity", 0.0, 0.2),
              "CAPEX total ($)": ("capex_total", 1e7, 1.5e8)}
        if base.h2_elec_kwh_per_kg > 0:
            AX["Electrolysis electricity (kWh/kg H₂)"] = ("h2_elec_kwh_per_kg", 40.0, 70.0)
        if base.c_h2 > 0:
            AX["Hydrogen price ($/kg)"] = ("c_h2", 0.5, 8.0)
    else:
        AX = {"Faradaic efficiency (fraction)": ("faradaic_efficiency", 0.3, 0.95),
              "Cell voltage (V)": ("cell_voltage", 2.0, 4.5),
              "Electricity price ($/kWh)": ("c_elec", 0.02, 0.18),
              "Grid intensity (kg CO₂/kWh)": ("grid_intensity", 0.005, 0.2),
              "CAPEX total ($)": ("capex_total", 1e7, 1.5e8)}
    cc1, cc2 = st.columns(2)
    xlab = cc1.selectbox("Horizontal axis", list(AX), index=0)
    ylab = cc2.selectbox("Vertical axis", list(AX), index=2 if c["thermal"] else 3)
    if AX[xlab][0] == AX[ylab][0]:
        st.warning("Choose two different levers.")
    else:
        xf, x0, x1 = AX[xlab]
        yf, y0, y1 = AX[ylab]
        env = feasibility_envelope(base, xf, np.linspace(x0, x1, 60),
                                   yf, np.linspace(y0, y1, 60), cp)
        st.plotly_chart(charts.envelope_heatmap(env["X"], env["Y"], env["mac"],
                                                env["feasible"], xlab, ylab,
                                                scale=1000.0, unit="$/t CO₂"),
                        width="stretch")
        inside = (x0 <= getattr(base, xf) <= x1) and (y0 <= getattr(base, yf) <= y1)
        st.metric("Viable share of the swept region", f"{env['feasible'].mean():.0%}")
        st.caption(
            f"Deterministic 60 × 60 grid. White line: abatement cost = "
            f"{cp_t:,.0f} $/t CO₂. Blank cells: no net abatement. Colour is capped "
            f"at the 95th percentile of the plotted values. Your scenario sits at "
            f"{xlab.split(' (')[0].lower()} {getattr(base, xf):.3g}, "
            f"{ylab.split(' (')[0].lower()} {getattr(base, yf):.3g}"
            + ("." if inside else " — outside the swept ranges.")
            + " The swept ranges are fixed display ranges, not uncertainty ranges.")

with t_sens:
    st.markdown("**Which uncertain input moves the answer most?**")
    target = st.segmented_control(
        "Quantity analysed", ["Abatement cost", "Viable or not"], default="Abatement cost",
        help="“Viable or not” analyses the yes/no outcome (net removal and cost "
             "below the carbon price). It is bounded, so it stays reliable when "
             "many cases have no defined abatement cost.")
    bounds = _bounds_from_distributions(a.distributions, base)
    try:
        with st.spinner("Running Sobol analysis"):
            sob, diag = sobol_indices(
                base, bounds, n=512,
                target="feasible" if target == "Viable or not" else "mac",
                carbon_price_usd_per_kg=cp, return_diagnostics=True)
    except ValueError as exc:
        sob, diag = None, None
        st.warning(f"Not computed: {exc}", icon=":material/block:")
    if sob:
        names = sorted(sob, key=lambda n: sob[n]["ST"], reverse=True)
        st.plotly_chart(
            charts.sobol_tornado([_LABEL.get(n, n) for n in names],
                                 [sob[n]["S1"] for n in names],
                                 [sob[n]["ST"] for n in names]), width="stretch")
        if diag["reliable"]:
            st.caption(f"Largest total-order index: **{_LABEL.get(names[0], names[0])}**. "
                       f"A low first-order with a high total-order index means the "
                       f"input acts through interactions.")
        else:
            st.warning(f"Indicative only — {diag['reason']}.", icon=":material/warning:")
        s1_sum = sum(max(sob[n]["S1"], 0.0) for n in names)
        if s1_sum < 0.5:
            st.info(f"The first-order indices add up to only {s1_sum:.0%} of the "
                    f"variance. The spread of this quantity comes mostly from "
                    f"inputs acting together (for the abatement cost, typically "
                    f"the cases where net abatement approaches zero), so the "
                    f"order of the bars is fragile. “Viable or not” is the more "
                    f"robust view here.", icon=":material/info:")
        st.caption("Variance-based (Sobol) indices, Saltelli sampling, N = 512. "
                   "Each input is varied over the central 90% of the same "
                   "distribution the Monte-Carlo uses, so the ranking answers "
                   "“given what is not known, what matters” and depends on those "
                   "ranges. No confidence intervals are computed for the indices.")
        with st.expander("Ranges used"):
            st.dataframe([{"input": _LABEL.get(f, f), "low": f"{lo:.4g}", "high": f"{hi:.4g}"}
                          for f, (lo, hi) in bounds.items()],
                         hide_index=True, width="stretch")

with t_prov:
    if registry is not None:
        st.markdown("**Every input of the loaded scenario, its uncertainty and its source**")
        st.dataframe(registry.table(), hide_index=True, width="stretch")
        st.caption("`eff_std` is the standard deviation actually used: the "
                   "larger of the declared one and the floor for the tier "
                   "(COMPUTED 5%, LAB_VALIDATED 3%, LIT_EXTRACTED 20%, ESTIMATED "
                   "40% of the value). The floors are modelling choices.")
    else:
        st.info("The current scenario comes from the levers, so no input has a "
                "declared source or uncertainty. Export it from *Report and "
                "export*, add `std`, `tier` and `source` to each value, and load "
                "it back to get a sourced analysis.", icon=":material/info:")
