"""
co2dash application — entry point and shared frame.

This file runs on every rerun, for every page. It owns the INPUTS (sidebar),
builds one Scenario and one Assessment from them, stores both in
`st.session_state["ctx"]`, and hands over to the selected page. Pages only read
that context and draw; every number comes from `co2dash.*` functions.

Run:  streamlit run app/streamlit_app.py     (needs: pip install -e ".[ui]")
"""
import dataclasses
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))
sys.path.insert(0, _HERE)

import streamlit as st

import co2dash
from co2dash import (RXN_CO, RXN_FORMATE, RXN_METHANOL, Scenario, ScenarioError,
                     assess, load_scenario_text)
from co2dash.decision import route_of
from co2dash.defaults import CONVENTIONAL_PRICE, GENERIC_DEFAULTS
from co2dash.reactions import get_route
from co2dash.thermal import ThermalScenario
from co2dash.validation_thermal import JRC, derived as jrc_derived
from co2dash.energy import apply_to_scenario, get_energy, list_regions
from co2dash.report import code_revision, sha256_bytes
import auth
import ui_common as ui

st.set_page_config(page_title="co2dash — CO₂ utilisation decision support",
                   layout="wide", page_icon=":material/hub:")

# Sign-in gate. Open when no identity provider is configured (local use);
# otherwise nothing below this line runs for a visitor who is not invited.
USER_EMAIL = auth.require_login()

# CO first, deliberately: methanol needs 6 electrons per molecule, so at the
# default levers its net abatement is negative and the app would open on "Not
# climate-positive" — true for that route, but it reads as a broken tool.
PRODUCTS = {"CO (2 e⁻)": ("co", RXN_CO), "Formate (2 e⁻)": ("formate", RXN_FORMATE),
            "Methanol (6 e⁻)": ("methanol", RXN_METHANOL)}
D = GENERIC_DEFAULTS
PROCESSES = {"Thermal hydrogenation": "thermal", "Electrolysis": "electrochemical"}
H2_ONSITE, H2_BOUGHT = "Made on site (electrolysis)", "Purchased"
JRC_SRC = "JRC EUR 27629 EN (2016) methanol plant"


@st.cache_data(show_spinner=False, ttl=3600)
def _revision() -> dict:
    return code_revision(os.path.join(_HERE, ".."))


# ===================================================================== sidebar
files, warnings = [], []
registry, base, scenario_label = None, None, "What-if levers"

with st.sidebar:
    st.subheader("1 · Scenario", divider="gray")
    uploaded = st.file_uploader(
        "Scenario file (.yaml), optional", type=["yaml", "yml"], key="yaml_up",
        help="A complete scenario where each value carries `value / std / tier / "
             "source`. It replaces the levers below and makes the uncertainty "
             "follow the data tiers. Template: examples/example_SCENARIO_CO2-to-CO.yaml, "
             "or export one from the Report page.")
    if uploaded is not None:
        raw = uploaded.getvalue()
        try:
            base, registry = load_scenario_text(raw.decode("utf-8"))
            scenario_label = f"Scenario file: {uploaded.name}"
            files.append({"role": "scenario", "name": uploaded.name,
                          "sha256": sha256_bytes(raw), "bytes": len(raw)})
            st.success("Scenario loaded from the file. The levers are hidden "
                       "while it is in use; remove the file to get them back.",
                       icon=":material/description:")
        except (ScenarioError, UnicodeDecodeError) as exc:
            st.error(f"**The scenario file was not used.** {exc}\n\nThe results "
                     f"below come from the levers instead.", icon=":material/error:")
            warnings.append(f"scenario file {uploaded.name} rejected: {exc}")

    if base is None:
        st.caption("Your hypotheses. Each lever is an assumption, not a measurement.")
        process = st.segmented_control(
            "Process", list(PROCESSES), default="Thermal hydrogenation", key="process",
            help="Thermal: CO₂ and H₂ over a solid catalyst, the usual route for "
                 "oxides. Electrolysis: CO₂ reduced in an electrochemical cell.",
        ) or "Thermal hydrogenation"
        thermal = PROCESSES[process] == "thermal"
        if thermal:
            route = get_route("methanol_thermal")
            rkey, rxn, product_name = route.product, route.reaction, route.label
            st.caption(f"Product: **methanol**, CO₂ + 3 H₂ → CH₃OH + H₂O. Slider "
                       f"starting values for the catalyst and the loop are those "
                       f"of the {JRC_SRC}; see *Methods and limits*.")
            x_conv = st.slider(
                "CO₂ conversion per pass (fraction)", 0.01, 0.60, JRC["co2_conv_per_pass"], 0.01,
                help="Share of the CO₂ entering the reactor that reacts in one "
                     "pass. Nothing checks it against thermodynamic equilibrium "
                     "at your temperature and pressure.")
            sel = st.slider(
                "Selectivity to methanol (fraction)", 0.10, 1.00, 0.95, 0.01,
                help="Share of the converted CO₂ that becomes methanol; the rest "
                     "is CO. CO is recycled in this model, so a low selectivity "
                     "costs recycle, not feed.")
            sty = st.slider(
                "Space-time yield (kg methanol / kg catalyst / h)", 0.05, 5.00,
                round(jrc_derived()["space_time_yield"], 2), 0.01,
                help="Sets how much catalyst the plant holds, and so the cost of "
                     "replacing it.")
            h2_mode = st.segmented_control(
                "Hydrogen supply", [H2_ONSITE, H2_BOUGHT], default=H2_ONSITE,
                key="h2_mode",
                help="On site: the electrolyser's electricity is added to the "
                     "plant's, at your electricity price and grid intensity; put "
                     "the electrolyser in the CAPEX. Purchased: you give a price "
                     "and a carbon intensity per kg of H₂.") or H2_ONSITE
            if h2_mode == H2_ONSITE:
                h2_kwh = st.slider(
                    "Electrolysis electricity (kWh/kg H₂)", 40.0, 75.0,
                    round(jrc_derived()["electrolysis_kwh_per_kg_h2"], 1), 0.1,
                    help=f"Starting value derived from the {JRC_SRC}: electricity "
                         f"with and without the electrolyser, and the O₂ it releases.")
                c_h2, h2_ci = 0.0, 0.0
            else:
                h2_kwh = 0.0
                c_h2 = st.slider("Hydrogen price ($/kg H₂)", 0.5, 12.0,
                                 float(D["c_h2"].value), 0.1,
                                 help=f"Starting value: {D['c_h2'].source}.")
                h2_ci = st.slider(
                    "Hydrogen carbon intensity (kg CO₂e/kg H₂)", 0.0, 25.0, 0.0, 0.1,
                    help="Emissions of making and delivering the H₂ you buy. The "
                         "starting value of 0 is an assumption of fully renewable "
                         "hydrogen, not a datum: enter your supplier's figure.")
        else:
            product_name = st.selectbox(
                "Product the cell makes", list(PRODUCTS),
                help="Fixes the stoichiometry: electrons per molecule, molar mass, "
                     "kg CO₂ consumed per kg of product.")
            rkey, rxn = PRODUCTS[product_name]
            fe = st.slider("Faradaic efficiency (fraction)", 0.05, 1.0, 0.60, 0.01,
                           help="Share of the current that makes the target product. "
                                "Energy scales as 1/FE.")
            vcell = st.slider("Cell voltage (V)", 1.5, 5.0, 3.0, 0.1,
                              help="Full-cell operating voltage. Energy scales linearly with it.")
        c_elec = st.slider("Electricity price ($/kWh)", 0.01, 0.20, 0.06, 0.005,
                           format="%.3f")
        capex = st.slider("Total plant CAPEX (M$)", 10.0, 200.0, 50.0, 5.0,
                          help="An estimate unless you have a costed design. "
                               "Include the electrolyser if hydrogen is made on "
                               "site.") * 1e6
        phi = st.slider("End-of-life release φ (fraction)", 0.0, 1.0, 0.10, 0.05,
                        help="Share of the product's carbon re-emitted later. "
                             "0 = durable material, 1 = fuel that is burned.")
        if thermal:
            with st.expander("Loop and catalyst assumptions"):
                purge = st.number_input(
                    "Purge (fraction of the recycle gas)", 0.0, 1.0,
                    JRC["purge_fraction"], 0.005, format="%.3f",
                    help="Sets the overall yield together with the per-pass "
                         "conversion. One purge only: a real plant loses more.")
                p_loop = st.number_input("Loop pressure (bar)", 1.0, 500.0,
                                         JRC["p_loop_bar"], 1.0)
                p_co2 = st.number_input("CO₂ delivery pressure (bar)", 0.1, 500.0,
                                        JRC["p_co2_feed_bar"], 0.5)
                p_h2 = st.number_input("H₂ delivery pressure (bar)", 0.1, 500.0,
                                       JRC["p_h2_feed_bar"], 1.0)
                dp = st.number_input(
                    "Loop pressure drop (bar)", 0.0, 100.0, 0.0, 0.5,
                    help="What the recycle compressor makes up. 0 means recycle "
                         "compression is not counted: enter your value.")
                eta_c = st.number_input(
                    "Compressor efficiency (isothermal, fraction)", 0.05, 1.0, 1.0, 0.05,
                    help="1 gives the ideal minimum work, a lower bound. Enter "
                         "your compressor's value.")
                t_comp = st.number_input("Compression temperature (K)", 250.0, 500.0,
                                         round(JRC["t_intercool_k"], 0), 1.0)
                e_other = st.number_input(
                    "Other plant electricity (kWh/kg product)", 0.0, 10.0, 0.0, 0.01,
                    help="Pumps, utilities: anything not modelled here.")
                c_cat = st.number_input(
                    "Catalyst price ($/kg)", 0.0, 1e6, JRC["price_catalyst_kg"], 1.0,
                    help=f"Starting value is the Cu/ZnO/Al₂O₃ price of the "
                         f"{JRC_SRC}, in EUR 2014, not converted.")
                cat_life = st.number_input(
                    "Catalyst lifetime (h on stream)", 100.0, 200000.0,
                    JRC["hours_per_yr"], 500.0,
                    help="Starting value: renewed once a year in the same report.")
                q_heat = st.number_input(
                    "External process heat (kWh th/kg product)", 0.0, 20.0, 0.0, 0.05,
                    help="Heat bought from outside for distillation and "
                         f"preheating. 0 assumes the plant covers its own needs "
                         f"with reaction heat, as the {JRC_SRC} does; that plant's "
                         f"gross heating need is 0.44 kWh/kg.")
                c_heat = st.number_input("Heat price ($/kWh th)", 0.0, 1.0, 0.0, 0.005,
                                         format="%.3f")
                heat_ci = st.number_input("Heat carbon intensity (kg CO₂/kWh th)",
                                          0.0, 1.0, 0.0, 0.01)
                st.caption("Compression is ideal-gas and gross: heat integration "
                           "is not modelled. Heat demand is your input, not derived.")
        with st.expander("Market and plant assumptions"):
            cq = CONVENTIONAL_PRICE[rkey]
            lcop_conv = st.number_input(
                "Conventional product price ($/kg)", 0.0, 10.0, float(cq.value), 0.01,
                key=f"conv_{rkey}",
                help=f"What the incumbent product costs. Default: {cq.source}. "
                     f"The abatement cost is the premium over this price.")
            annual_kt = st.number_input(
                "Annual production (kt/yr)", 0.1, 5000.0,
                D["annual_production_kg"].value / 1e6, 1.0,
                help="CAPEX and fixed O&M are spread over this output.")
            opex_fix = st.number_input("Fixed O&M (M$/yr)", 0.0, 500.0,
                                       D["opex_fix_per_yr"].value / 1e6, 0.5) * 1e6
            c_co2 = st.number_input("CO₂ feed cost ($/t CO₂)", 0.0, 1000.0,
                                    D["c_co2"].value * 1e3, 5.0,
                                    help=f"Default: {D['c_co2'].source}.") / 1e3
            disc = st.number_input("Discount rate (%/yr)", 0.0, 30.0,
                                   D["disc_rate"].value * 100, 0.5) / 100
            life = st.number_input("Plant lifetime (yr)", 1.0, 50.0,
                                   D["lifetime_yr"].value, 1.0)
            e_cap = st.number_input("Capture emissions (kg CO₂/kg product)", 0.0, 5.0,
                                    D["e_capture"].value, 0.01)
            e_proc = st.number_input("Other process emissions (kg CO₂/kg product)",
                                     0.0, 5.0, D["e_process"].value, 0.01)
            st.caption("Defaults are generic placeholders with the sources shown "
                       "in the tooltips. Replace them with your own.")
        grid_default = 0.05
    else:
        thermal = route_of(base) == "thermal"
    region_names = list_regions()
    region_opts = ["Custom value"] + list(region_names.values())
    region_pick = st.selectbox(
        "Electricity carbon intensity: region", region_opts, index=0,
        help="Annual-average grid intensities for 2024 from cited public "
             "sources (static values, not a live feed). Only the carbon "
             "intensity changes — the electricity price stays as you set it.")
    region_code = next((c for c, n in region_names.items() if n == region_pick), None)
    if base is None:
        grid = st.slider("Grid intensity (kg CO₂/kWh)", 0.0, 0.8, grid_default, 0.005,
                         format="%.3f", disabled=region_code is not None,
                         help="Carbon intensity of the electricity used. It "
                              "decides whether the route removes CO₂ at all.")
        base = ThermalScenario(
            molar_mass_prod=rxn.molar_mass_prod, m_co2=rxn.kg_co2_per_kg_prod,
            m_h2=rxn.kg_h2_per_kg_prod, h2_per_carbon=route.h2_per_carbon,
            co2_conversion=x_conv, selectivity=sel, space_time_yield=sty,
            catalyst_lifetime_h=cat_life, purge_fraction=purge, pressure_bar=p_loop,
            p_feed_co2_bar=p_co2, p_feed_h2_bar=p_h2, loop_pressure_drop_bar=dp,
            compression_temperature_k=t_comp, compressor_efficiency=eta_c,
            e_elec_other=e_other, h2_elec_kwh_per_kg=h2_kwh, capex_total=capex,
            annual_production_kg=annual_kt * 1e6, opex_fix_per_yr=opex_fix,
            disc_rate=disc, lifetime_yr=life, c_co2=c_co2, c_elec=c_elec, c_h2=c_h2,
            c_catalyst=c_cat, lcop_conventional=lcop_conv, grid_intensity=grid,
            h2_carbon_intensity=h2_ci, e_capture=e_cap, e_process=e_proc,
            release_fraction=phi, heat_kwh_per_kg=q_heat, c_heat=c_heat,
            heat_carbon_intensity=heat_ci) if thermal else Scenario(
            n_electrons=rxn.n_electrons, molar_mass_prod=rxn.molar_mass_prod,
            m_co2=rxn.kg_co2_per_kg_prod, m_h2=0.0,
            faradaic_efficiency=fe, cell_voltage=vcell, capex_total=capex,
            annual_production_kg=annual_kt * 1e6, opex_fix_per_yr=opex_fix,
            disc_rate=disc, lifetime_yr=life, c_co2=c_co2, c_elec=c_elec, c_h2=0.0,
            lcop_conventional=lcop_conv, grid_intensity=grid, e_capture=e_cap,
            e_process=e_proc, release_fraction=phi)
        scenario_label = f"What-if levers: {product_name}"
    if region_code is not None:
        _e = get_energy(region_code)
        base = apply_to_scenario(base, region_code)
        _q = _e["grid_intensity"]
        st.caption(f"**{_e['name']}**: {_q.value:.3f} kg CO₂/kWh. Source: {_q.source}")
        scenario_label += f" · grid: {_e['name']}"

    st.subheader("2 · Decision threshold", divider="gray")
    carbon_price_t = st.slider(
        "Carbon price ($/t CO₂)", 0, 3000, 300, 10,
        help="The value of a tonne of CO₂ avoided that the route is judged "
             "against: a carbon tax, an allowance price, a subsidy or an "
             "internal price. Your input — no market value is assumed.")
    carbon_price = carbon_price_t / 1000.0

    st.subheader("3 · Your data, optional", divider="gray")
    ud_csv = desc_up = dft_up = None
    if not thermal:
        ud_csv = st.file_uploader(
            "Measured catalysts (.csv)", type=["csv"], key="ud_csv",
            help="One row per catalyst: FE, cell voltage, current density. Used on "
                 "the Compare page.")
    if thermal:
        desc_up = st.file_uploader(
            "Oxide surface descriptors (.csv)", type=["csv"], key="desc",
            help="One row per surface and descriptor (oxygen-vacancy formation, "
                 "adsorption of H, CO, OH), each with its method and source. "
                 "Used on the Oxide screening page, which has the template.")
    else:
        dft_up = st.file_uploader(
            "DFT workbook (.xlsx)", type=["xlsx"], key="dft",
            help="One sheet per adsorbed intermediate (*CO, *CHO, *COOH); each row "
                 "a site configuration and its adsorption energy. Used on the "
                 "Catalyst discovery page.")
    st.caption("Files are processed in memory for this session and are not "
               "stored by the app.")
    for role, up in (("measurements", ud_csv), ("DFT workbook", dft_up),
                     ("oxide descriptors", desc_up)):
        if up is not None:
            b = up.getvalue()
            files.append({"role": role, "name": up.name,
                          "sha256": sha256_bytes(b), "bytes": len(b)})

auth.account_box(USER_EMAIL)

# ----------------------------------------------- model-derived cell voltage
# Set on the Catalyst discovery page. The origin of each performance input is
# tracked so an assumed value can never be presented as a predicted one.
kpi_origin = ({"co2_conversion": "assumed", "selectivity": "assumed",
               "space_time_yield": "assumed"} if thermal else
              {"faradaic_efficiency": "assumed", "cell_voltage": "assumed"})
chain_v = None if thermal else st.session_state.get("chain_v_cell")
if chain_v is not None:
    base = dataclasses.replace(base, cell_voltage=float(chain_v))
    kpi_origin["cell_voltage"] = "DFT"
    scenario_label += f" · V_cell from {st.session_state.get('chain_label', 'DFT')}"
chain_unsourced = bool(chain_v is not None
                       and st.session_state.get("chain_unsourced_anchor"))
if chain_unsourced:
    warnings.append("cell voltage derived from an anchor with no cited source: "
                    "absolute values are not quotable")

assessment = assess(base, carbon_price, registry=registry, label=scenario_label,
                    n_mc=40_000, seed=0)

st.session_state["ctx"] = {
    "base": base, "registry": registry, "assessment": assessment,
    "carbon_price": carbon_price, "label": scenario_label,
    "kpi_origin": kpi_origin, "chain_label": st.session_state.get("chain_label", ""),
    "chain_unsourced": chain_unsourced, "files": files, "warnings": warnings,
    "csv": ud_csv, "dft": dft_up, "descriptors": desc_up, "thermal": thermal,
    "revision": _revision(),
}

# ================================================================= navigation
page = st.navigation([
    st.Page("app_pages/decision.py", title="Decision", icon=":material/gavel:",
            default=True),
    st.Page("app_pages/economics.py", title="Cost and climate",
            icon=":material/query_stats:"),
    st.Page("app_pages/compare.py", title="Compare options",
            icon=":material/compare_arrows:"),
    st.Page("app_pages/discovery.py",
            title="Oxide screening" if thermal else "Catalyst discovery",
            icon=":material/science:"),
    *([st.Page("app_pages/yield_model.py", title="Literature yield model",
               icon=":material/library_books:")] if thermal else []),
    st.Page("app_pages/report.py", title="Report and export",
            icon=":material/download:"),
    st.Page("app_pages/methods.py", title="Methods and limits",
            icon=":material/menu_book:"),
], position="top")

# A one-line status shared by every page: what is being assessed, and the answer.
with st.container(horizontal=True, vertical_alignment="center"):
    ui.verdict_badge(assessment.verdict)
    st.caption(f"{scenario_label} · carbon price {carbon_price_t:,} $/t CO₂")

page.run()

_rev = st.session_state["ctx"]["revision"]
st.divider()
st.caption(f"co2dash {co2dash.__version__} · code {_rev['commit'][:10]} ({_rev['status']}) · "
           f"Decision support for research prioritisation, not a plant cost "
           f"estimate. See *Methods and limits*.")
