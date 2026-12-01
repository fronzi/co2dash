"""Methods and limits page: what is computed, on what evidence, and where it stops."""
import streamlit as st

from co2dash.decision import P_FEASIBLE, P_MARGINAL, P_NET_GATE
from co2dash.energy import COUNTRY_PROFILES
from co2dash.report import method_limits
from co2dash.validation_thermal import SOURCE as JRC_SOURCE, validate_jrc2016
from co2dash.schema import TIER_REL_STD_FLOOR
import ui_common as ui

st.title("Methods and limits")
THERMAL = ui.ctx()["thermal"]
METHOD_LIMITS = method_limits(ui.ctx()["base"])
st.caption("Read this before quoting a number from the tool. Full derivations: "
           "`docs/METHODS.md`; validation evidence: `docs/VALIDATION_THERMAL.md`, "
           "`docs/OXIDE_DESCRIPTORS.md`, `docs/PERFORMANCE_MODEL.md` and "
           "`docs/VALIDATION.md`.")

t_what, t_eq, t_evid, t_data, t_gloss = st.tabs(
    ["What it is for", "Equations", "Evidence", "Built-in data", "Glossary"])

with t_what:
    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("**Use it to**")
            st.markdown(
                "- judge one CO₂-to-product route on climate benefit first, then cost\n"
                "- see whether ANY catalyst could change that judgement, or "
                "whether energy and prices decide\n"
                "- turn “make it better” into a target value per input\n"
                "- check laboratory measurements against chemical equilibrium "
                "and run them through your economics\n"
                "- compare methanol, methane and CO, sites and options under one "
                "carbon price\n"
                "- look up DFT surface descriptors of 3,032 oxides (OC22)\n"
                "- hand over a report whose inputs and assumptions can be audited")
    with c2:
        with st.container(border=True):
            st.markdown("**Know where it stops**")
            st.markdown("\n".join(f"- {m}" for m in METHOD_LIMITS[:6]))
    st.markdown("**How the verdict is assigned**")
    st.dataframe([
        {"verdict": "Not climate-positive", "rule": f"P(net abatement > 0) < {P_NET_GATE:.0%}"},
        {"verdict": "Feasible", "rule": f"otherwise, P(MAC < carbon price) ≥ {P_FEASIBLE:.0%}"},
        {"verdict": "Marginal", "rule": f"otherwise, P(MAC < carbon price) ≥ {P_MARGINAL:.0%}"},
        {"verdict": "Not feasible at this price", "rule": "otherwise"},
    ], hide_index=True, width="stretch")
    st.caption("The thresholds are a convention of this tool, exported with every "
               "report. The probabilities are frequencies over the Monte-Carlo "
               "draws: they describe the spread of the inputs you declared, not "
               "the chance that the model itself is right.")
    for m in METHOD_LIMITS[6:]:
        st.markdown(f"- {m}")

with t_eq:
    if THERMAL:
        st.markdown(
            "**Thermal hydrogenation loop.** *X* per-pass CO₂ conversion, *S* "
            "selectivity, ξ purge fraction of the recycle, ν mol H₂ per mol CO₂ "
            "fed (3 for methanol), *M* molar mass, *R* the gas constant.")
        st.latex(r"x=XS\qquad Y=\frac{x}{x+\xi(1-x)}\qquad "
                 r"m_i^\mathrm{feed}=\frac{m_i^\mathrm{stoich}}{Y}\qquad "
                 r"n_\mathrm{rec}=\frac{(1+\nu)(1-x)(1-\xi)}{x}")
        st.latex(r"E_\mathrm{el}=\frac{RT}{\eta M}\Big[\frac{1}{Y}\Big(\ln\frac{P}{p_{\mathrm{CO_2}}}"
                 r"+\nu\ln\frac{P}{p_{\mathrm{H_2}}}\Big)+n_\mathrm{rec}\ln\frac{P}{P-\Delta P}\Big]"
                 r"+E_\mathrm{other}+\varepsilon_\mathrm{elys}\,m_{\mathrm{H_2}}^\mathrm{feed}")
        st.latex(r"\mathrm{LCOP}=\frac{\mathrm{CAPEX}\cdot\mathrm{CRF}+\mathrm{OPEX_{fix}}}{\dot m}"
                 r"+c_{\mathrm{CO_2}}m_{\mathrm{CO_2}}^\mathrm{feed}+c_\mathrm{el}E_\mathrm{el}"
                 r"+c_{\mathrm{H_2}}m_{\mathrm{H_2}}^\mathrm{feed}"
                 r"+\frac{c_\mathrm{cat}}{\mathrm{STY}\cdot\tau_\mathrm{cat}}+c_\mathrm{other}")
        st.latex(r"\mathrm{net}=(1-\varphi)\,m_{\mathrm{CO_2}}^\mathrm{stoich}-I_\mathrm{grid}E_\mathrm{el}"
                 r"-\epsilon_{\mathrm{H_2}}m_{\mathrm{H_2}}^\mathrm{feed}-e_\mathrm{capture}-e_\mathrm{process}")
        st.caption("CO from the reverse water-gas shift is treated as recycled, "
                   "unconverted carbon. Compression is ideal-gas and isothermal, "
                   "divided by an efficiency, and gross. The yield is an upper "
                   "bound (one purge). The electrochemical equations below "
                   "apply to the electrolysis process only.")
    st.markdown("All quantities per kg of product. *n* electrons per molecule, "
                "*F* = 96 485 C/mol, *M* molar mass, FE faradaic efficiency, "
                "η rectifier efficiency.")
    st.latex(r"E_\mathrm{el}=\frac{nFV_\mathrm{cell}}{M\,\mathrm{FE}\,\eta_\mathrm{rect}}"
             r"\qquad \mathrm{CRF}=\frac{i(1+i)^L}{(1+i)^L-1}")
    st.latex(r"\mathrm{LCOP}=\frac{\mathrm{CAPEX}\cdot\mathrm{CRF}+\mathrm{OPEX_{fix}}}"
             r"{\dot m}+c_{\mathrm{CO_2}}m_{\mathrm{CO_2}}+c_\mathrm{el}E_\mathrm{el}"
             r"+c_{\mathrm{H_2}}m_{\mathrm{H_2}}")
    st.latex(r"\mathrm{net}=(1-\varphi)\,m_{\mathrm{CO_2}}-I_\mathrm{grid}E_\mathrm{el}"
             r"-e_\mathrm{capture}-e_\mathrm{process}\qquad "
             r"I^{*}=\frac{(1-\varphi)m_{\mathrm{CO_2}}-e_\mathrm{capture}-e_\mathrm{process}}"
             r"{E_\mathrm{el}}")
    st.latex(r"\mathrm{MAC}=\frac{\mathrm{LCOP}-\mathrm{LCOP_{conv}}}{\mathrm{net}}"
             r"\ \ (\mathrm{net}>0),\qquad \text{undefined otherwise}")
    st.markdown("Thresholds on the Decision page are roots of these expressions "
                "in one variable. Electricity price at which MAC equals a carbon "
                "price *p* (needs net > 0), with *A* the non-electricity cost:")
    st.latex(r"c_\mathrm{el}^{*}=\frac{p\cdot\mathrm{net}+\mathrm{LCOP_{conv}}-A}{E_\mathrm{el}}")
    st.markdown(
        "**Uncertainty.** Inputs are sampled (normal, lognormal or uniform) and "
        "pushed through the equations above; probabilities are frequencies over "
        "the draws. Sensitivity uses variance-based Sobol indices.")

with t_evid:
    if THERMAL:
        st.markdown(f"**Thermal engine against one published plant.** {JRC_SOURCE}. "
                    "Recomputed now from the published inputs.")
        st.dataframe([{"kind": r["kind"], "quantity": r["quantity"], "unit": r["unit"],
                       "published": f"{r['published']:.4g}", "model": f"{r['model']:.4g}",
                       "difference": f"{r['rel_diff']:+.2%}"}
                      for r in validate_jrc2016()], hide_index=True, width="stretch")
        st.caption("*prediction*: nothing fitted. *validation*: computed from the "
                   "published inputs after setting ONE parameter, the purge, so "
                   "that the overall yield equals the published 94%. "
                   "*consistency*: equal by construction, listed for "
                   "completeness. *comparison*: two different quantities, shown "
                   "side by side and not judged. The reference is a process "
                   "simulation, not a measured plant; prices are EUR 2014. "
                   "Details: `docs/VALIDATION_THERMAL.md`. No link from surface "
                   "descriptors to conversion or selectivity has been built or "
                   "validated.")
    st.markdown("What has been checked, and against what. These are the project's "
                "documented results; the app does not re-run them.")
    st.dataframe([
        {"part": "Energy, cost and CO₂ equations",
         "kind": "validation (nothing fitted)",
         "evidence": "Independent re-implementation of Jouny, Luc & Jiao (2018) and "
                     "comparison with Osorio-Tejada et al. (2024); docs/VALIDATION.md",
         "status": "documented"},
        {"part": "Equilibrium limit (methanol, methane, CO)",
         "kind": "computed from NIST and Chen et al. (1977) data",
         "evidence": "Internal checks: tabulated point, reaction enthalpies, "
                     "van 't Hoff, Le Chatelier; the JRC plant lies below it; "
                     "docs/EQUILIBRIUM_AND_CAPEX.md",
         "status": "not compared with a published equilibrium table"},
        {"part": "Catalyst headroom",
         "kind": "bound (no fitted value)",
         "evidence": "Ideal catalyst at the equilibrium limit; docs/CATALYST_HEADROOM.md",
         "status": "documented"},
        {"part": "Oxide surface descriptors",
         "kind": "extracted from public DFT data (OC22), no calculation",
         "evidence": "15,162 values on 9,085 surfaces of 3,032 oxides; 400 values "
                     "re-derived independently agree exactly; docs/OC22_DFT_TABLE.md",
         "status": "documented; one sampled site, no vacancies"},
        {"part": "Literature yield model",
         "kind": "held-out by publication and by catalyst family",
         "evidence": "R² 0.37 (0.31 to 0.44 over 50 partitions) on unseen "
                     "publications, 0.05 on an unseen family; conversion and "
                     "selectivity models not usable, no estimate offered; "
                     "docs/PERFORMANCE_MODEL.md",
         "status": "documented; weak"},
        {"part": "Oxide descriptors → yield",
         "kind": "pre-registered experiment",
         "evidence": "No improvement by the criteria fixed in advance; "
                     "docs/OXIDE_DESCRIPTORS.md",
         "status": "negative result"},
        {"part": "Descriptor → faradaic efficiency, conversion or selectivity",
         "kind": "—", "evidence": "No model exists in this tool",
         "status": "not available"},
        {"part": "Your scenario's inputs", "kind": "—",
         "evidence": "Range and unit checks only", "status": "not verified by the tool"},
        {"part": "Agreement with a built or piloted plant", "kind": "—",
         "evidence": "None", "status": "not verified"},
    ], hide_index=True, width="stretch")
    st.caption("Validating the equations against published analyses shows the "
               "arithmetic is right. It does not show that any particular "
               "scenario is realistic.")

with t_data:
    st.markdown("**Uncertainty floors by data tier** — the smallest relative "
                "standard deviation the tool accepts for a value of that tier. "
                "Modelling choices, open to challenge.")
    st.dataframe([{"tier": t.name, "relative floor": f"{v:.0%}"}
                  for t, v in TIER_REL_STD_FLOOR.items()], hide_index=True, width="stretch")
    st.markdown("**Grid carbon intensities** — static values typed in from the "
                "sources named, not fetched or re-checked by the app. Verify "
                "before quoting.")
    st.dataframe([{"region": p.name, "kg CO₂e/kWh": p.grid_intensity.value,
                   "sd used": round(p.grid_intensity.effective_std(), 3),
                   "source": p.grid_intensity.source}
                  for p in COUNTRY_PROFILES.values()], hide_index=True, width="stretch")
    st.markdown("**Data handling.** Uploaded files are read in memory for the "
                "current session. The app writes nothing to disk and calls no "
                "external service. On a hosted instance the operator's "
                "infrastructure and logs are outside the app's control.")

with t_gloss:
    st.markdown(
        "- **LCOP** — levelised cost of product, $/kg.\n"
        "- **MAC** — marginal abatement cost: cost premium over the conventional "
        "product per tonne of CO₂ avoided, $/t.\n"
        "- **Net abatement** — CO₂ kept out of the atmosphere per kg of product, "
        "after end-of-life release and after the emissions of electricity, "
        "capture and processing.\n"
        "- **Break-even grid intensity** — electricity carbon intensity at which "
        "net abatement is zero.\n"
        "- **Faradaic efficiency (FE)** — share of the current that makes the "
        "target product.\n"
        "- **Carbon price** — the value per tonne of CO₂ avoided the route is "
        "judged against (tax, allowance, subsidy, or internal price).\n"
        "- **Data tier** — computed, lab-validated, literature-extracted or "
        "estimated; sets the minimum uncertainty of a value.\n"
        "- **U_L, limiting potential** — the potential at which every "
        "electrochemical step is downhill in the CHE model, V vs RHE.\n"
        "- **Sobol total-order index** — share of the output variance an input "
        "is involved in, alone or through interactions.")
