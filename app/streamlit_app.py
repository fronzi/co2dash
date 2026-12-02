"""
co2dash application — entry point and shared frame.

This file runs on every rerun, for every page. It owns the INPUTS (sidebar),
builds one Scenario and one Assessment from them, stores both in
`st.session_state["ctx"]`, and hands over to the selected page. Pages only read
that context and draw; every number comes from `co2dash.*` functions.

Run:  streamlit run app/streamlit_app.py     (needs: pip install -e ".[ui]")
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.realpath(os.path.join(_HERE, "..", "src"))
sys.path.insert(0, _SRC)
sys.path.insert(0, _HERE)


def _drop_stale_package() -> None:
    """A hosted Python process can outlive a code update: Streamlit reruns this
    file but keeps `co2dash` modules imported by the previous version (they
    live outside app/, so they are not reloaded), or a copy installed in
    site-packages at build time. Then a new name is missing and the app fails
    with ImportError. If the loaded package is not the one in src/, or its
    version differs from src/, forget it so the import below reads src/."""
    import re
    mod = sys.modules.get("co2dash")
    if mod is None:
        return
    try:
        with open(os.path.join(_SRC, "co2dash", "__init__.py"), encoding="utf-8") as fh:
            want = re.search(r'__version__ = "([^"]+)"', fh.read()).group(1)
    except (OSError, AttributeError):
        return
    here = os.path.realpath(getattr(mod, "__file__", "") or "")
    if getattr(mod, "__version__", None) != want or not here.startswith(_SRC):
        for name in [k for k in sys.modules if k == "co2dash" or k.startswith("co2dash.")]:
            del sys.modules[name]


_drop_stale_package()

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
st.logo(os.path.join(_HERE, "assets", "co2dash_logo_app.png"), size="large")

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

EXAMPLES = os.path.normpath(os.path.join(_HERE, "..", "examples"))


class _ExampleFile:
    """A bundled example read from disk, with the two attributes the pages use
    from an uploaded file (`name`, `getvalue()`)."""

    def __init__(self, relpath: str):
        self.name = os.path.basename(relpath)
        with open(os.path.join(EXAMPLES, relpath), "rb") as fh:
            self._data = fh.read()

    def getvalue(self) -> bytes:
        return self._data


EXAMPLE_SCENARIOS = {
    "Methanol, EU grid — not climate-positive": "example_SCENARIO_thermal_A_EU-grid.yaml",
    "Methanol, onshore wind — not feasible at 300 $/t":
        "example_SCENARIO_thermal_B_wind_published-price.yaml",
    "Methanol, wind and hypothetical mid-price power — marginal":
        "example_SCENARIO_thermal_D_wind_HYPOTHETICAL-mid-price-power.yaml",
    "Methanol, wind and hypothetical cheap power — feasible":
        "example_SCENARIO_thermal_C_wind_HYPOTHETICAL-cheap-power.yaml",
    "Methanol, JRC 2016 plant as published": "example_SCENARIO_methanol_thermal_JRC2016.yaml",
    "CO by electrolysis": "example_SCENARIO_CO2-to-CO.yaml",
    "CO by electrolysis, favourable case": "example_SCENARIO_CO2-to-CO_favourable.yaml",
}
EXAMPLE_DESCRIPTORS = {
    "Zn and Zr oxides (OC22)": "example_DESCRIPTORS_A_Zn-Zr_oxides.csv",
    "Ga-containing oxides, CO/H/OH (OC22)": "example_DESCRIPTORS_B_Ga-containing_CO-H-OH.csv",
    "CO on every binary oxide (OC22)": "example_DESCRIPTORS_C_binary_oxides_CO.csv",
    "Synthetic test table": os.path.join("test_kit", "SYNTHETIC_oxide_descriptors.csv"),
}
EXAMPLE_MEASUREMENTS = {
    "Six Ag catalysts for CO (literature)": "example_YOUR-DATA-tab_measurements.csv",
}
NO_EXAMPLE = "None"

with st.sidebar:
    st.image(os.path.join(_HERE, "assets", "co2dash_logo_app.png"), width="stretch")
    st.subheader("1 · Scenario", divider="gray")
    uploaded = st.file_uploader(
        "Scenario file (.yaml), optional", type=["yaml", "yml"], key="yaml_up",
        help="A complete scenario where each value carries `value / std / tier / "
             "source`. It replaces the levers below and makes the uncertainty "
             "follow the data tiers. Template: examples/example_SCENARIO_CO2-to-CO.yaml, "
             "or export one from the Report page.")
    if uploaded is None:
        ex = st.selectbox(
            "…or load an example scenario", [NO_EXAMPLE] + list(EXAMPLE_SCENARIOS),
            key="example_scenario",
            help="Bundled with the app (the files in examples/ on GitHub). "
                 "The Guide explains what each one shows.")
        if ex != NO_EXAMPLE:
            uploaded = _ExampleFile(EXAMPLE_SCENARIOS[ex])
    if uploaded is not None:
        raw = uploaded.getvalue()
        try:
            base, registry = load_scenario_text(raw.decode("utf-8"))
            scenario_label = f"Scenario file: {uploaded.name}"
            files.append({"role": "scenario" + (" (bundled example)"
                                                if isinstance(uploaded, _ExampleFile) else ""),
                          "name": uploaded.name,
                          "sha256": sha256_bytes(raw), "bytes": len(raw)})
            st.success(("Example loaded: " + uploaded.name + ". The levers are "
                        "hidden while it is in use; set the example back to "
                        "None to get them back.")
                       if isinstance(uploaded, _ExampleFile) else
                       "Scenario loaded from the file. The levers are hidden "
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
            help="Thermal: CO₂ and H₂ over an oxide catalyst. Electrolysis: CO₂ "
                 "reduced on an oxide or oxide-derived electrode; for this process "
                 "the tool has the economics only, and no catalyst model.",
        ) or "Thermal hydrogenation"
        thermal = PROCESSES[process] == "thermal"
        if thermal:
            THERMAL_PRODUCTS = {"Methanol": "methanol_thermal",
                                "Methane (Sabatier)": "methane_thermal",
                                "CO (reverse water-gas shift)": "co_thermal"}
            t_pick = st.selectbox(
                "Product", list(THERMAL_PRODUCTS), key="thermal_product",
                help="Fixes the stoichiometry and the equilibrium model.")
            route = get_route(THERMAL_PRODUCTS[t_pick])
            rkey, rxn, product_name = route.product, route.reaction, route.label
            pshort = t_pick.split(" (")[0].lower() if t_pick != "Methanol" else "methanol"
            if route.key == "methanol_thermal":
                st.caption(f"CO₂ + 3 H₂ → CH₃OH + H₂O. Slider starting values for "
                           f"the catalyst and the loop are those of the {JRC_SRC}; "
                           f"see *Methods and limits*.")
            else:
                st.warning(f"**{rxn.name.replace(' (thermal)', '')}.** The catalyst "
                           f"and loop starting values below are those of the "
                           f"methanol plant ({JRC_SRC}); no published plant for "
                           f"this product is encoded. Replace them with your own.",
                           icon=":material/warning:")
            x_conv = st.slider(
                "CO₂ conversion per pass (fraction)", 0.01, 0.60, JRC["co2_conv_per_pass"], 0.01,
                help="Share of the CO₂ entering the reactor that reacts in one "
                     "pass. Your catalyst's value at the conditions of the loop. "
                     "The Decision page warns if conversion × selectivity is "
                     "above the chemical-equilibrium limit at the reactor "
                     "temperature and pressure set under *Loop and catalyst "
                     "assumptions*.")
            sel = st.slider(
                f"Selectivity to {pshort} (fraction)", 0.10, 1.00, 0.95, 0.01,
                help=f"Share of the converted CO₂ that becomes {pshort}; the "
                     "rest is by-product (mainly CO). By-products are recycled "
                     "in this model, so a low selectivity costs recycle "
                     "compression, not extra feed.")
            sty = st.slider(
                f"Space-time yield (kg {pshort} / kg catalyst / h)", 0.05, 5.00,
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
                           format="%.3f",
                           help="What the plant pays per kWh, including the "
                                "electrolyser's electricity when hydrogen is made "
                                "on site. Usually the largest cost: see the cost "
                                "chart on the Decision page.")
        capex = st.slider("Total plant CAPEX (M$)", 10.0, 200.0, 50.0, 5.0,
                          help="The investment for the whole plant. An estimate "
                               "unless you have a costed design. "
                               + ("Include the electrolyser if hydrogen is made "
                                  "on site." if thermal else
                                  "Include the electrolysis stacks and balance "
                                  "of plant.")) * 1e6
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
                p_loop = st.number_input(
                    "Loop pressure (bar)", 1.0, 500.0, JRC["p_loop_bar"], 1.0,
                    help="Pressure of the synthesis loop. Sets the compression "
                         "work and, with the temperature, the equilibrium limit.")
                T_START = {"methanol_thermal": 523.0, "methane_thermal": 573.0,
                           "co_thermal": 1073.0}[route.key]
                t_react = st.number_input(
                    "Reactor temperature (K)", 0.0, 1400.0, T_START, 5.0,
                    key=f"t_react_{route.key}",
                    help="Sets the chemical-equilibrium limit of the per-pass "
                         "conversion (ideal gas; NIST WebBook and, for methanol, "
                         f"Chen et al. 1977). The starting value {T_START:.0f} K "
                         "is an assumption, not taken from a plant report. 0 "
                         "switches the limit off.")
                p_co2 = st.number_input(
                    "CO₂ delivery pressure (bar)", 0.1, 500.0, JRC["p_co2_feed_bar"], 0.5,
                    help="Pressure at which CO₂ arrives; it is compressed from "
                         "here to the loop pressure.")
                p_h2 = st.number_input(
                    "H₂ delivery pressure (bar)", 0.1, 500.0, JRC["p_h2_feed_bar"], 1.0,
                    help="Pressure at which H₂ arrives (an electrolyser outlet, "
                         "or a pipeline); compressed from here to the loop.")
                dp = st.number_input(
                    "Loop pressure drop (bar)", 0.0, 100.0, 0.0, 0.5,
                    help="What the recycle compressor makes up. 0 means recycle "
                         "compression is not counted: enter your value.")
                eta_c = st.number_input(
                    "Compressor efficiency (isothermal, fraction)", 0.05, 1.0, 1.0, 0.05,
                    help="1 gives the ideal minimum work, a lower bound. Enter "
                         "your compressor's value.")
                t_comp = st.number_input(
                    "Compression temperature (K)", 250.0, 500.0,
                    round(JRC["t_intercool_k"], 0), 1.0,
                    help="Gas temperature after each intercooler. Higher means "
                         "more compression work.")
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
                if route.key == "co_thermal" and t_react > 0:
                    from co2dash.equilibrium import reaction_thermo
                    q_min = max(0.0, reaction_thermo("rwgs", t_react)["dH"]
                                / rxn.molar_mass_prod / 3.6e6)
                    st.caption(f"The reverse water-gas shift is endothermic: at least "
                               f"**{q_min:.2f} kWh of heat per kg CO** at {t_react:.0f} K "
                               f"(reaction enthalpy, NIST data). Real plants need "
                               f"more. Enter its price and carbon intensity below: "
                               f"at 0 the heat is free and carbon-free.")
                else:
                    q_min = 0.0
                q_heat = st.number_input(
                    "External process heat (kWh th/kg product)", 0.0, 20.0,
                    round(q_min, 3), 0.05, key=f"q_heat_{route.key}",
                    help="Heat bought from outside for distillation and "
                         f"preheating. 0 assumes the plant covers its own needs "
                         f"with reaction heat, as the {JRC_SRC} does; that plant's "
                         f"gross heating need is 0.44 kWh/kg.")
                c_heat = st.number_input(
                    "Heat price ($/kWh th)", 0.0, 1.0, 0.0, 0.005, format="%.3f",
                    help="Price of the external heat above. 0 means free: enter "
                         "your value if you buy heat.")
                heat_ci = st.number_input(
                    "Heat carbon intensity (kg CO₂/kWh th)", 0.0, 1.0, 0.0, 0.01,
                    help="Emissions per kWh of the external heat. 0 means "
                         "carbon-free heat: enter your value.")
                st.markdown("**Investment that depends on the catalyst**")
                from co2dash.thermal import LOOP_SHARE_HIGH, LOOP_SHARE_LOW
                loop_f = st.number_input(
                    "Share of the investment in the synthesis loop (fraction)",
                    0.0, 1.0, round(LOOP_SHARE_LOW, 2), 0.01,
                    help="Reactor, recycle compressor and loop heat exchangers. "
                         "This part scales with the gas flow through the reactor, "
                         "which falls as the per-pass conversion rises. Starting "
                         f"value {LOOP_SHARE_LOW:.2f}: the reactor's share of the "
                         "equipment cost of a published 5 kt/day plant (Nyári et "
                         "al., J. CO₂ Util. 2020, Table A4). With compressors and "
                         f"heat exchangers it would be up to {LOOP_SHARE_HIGH:.2f}. "
                         "These are shares of the synthesis plant without "
                         "electrolyser: if your investment includes the "
                         "electrolyser, scale the share down. 0: the investment "
                         "does not depend on the catalyst.")
                capex_n = st.number_input(
                    "Cost-capacity exponent", 0.3, 1.0, 0.6, 0.05,
                    help="Cost ∝ capacity^n. 0.6 is the 'six-tenths' rule "
                         "(Williams, Chem. Eng. 1947); published values span "
                         "about 0.3 to 0.85.")
                x_ref = st.number_input(
                    "Carbon per pass the investment was costed for", 0.0, 1.0,
                    JRC["co2_to_meoh_per_pass"], 0.01,
                    help="The design your investment figure belongs to. Starting "
                         f"value: about 21 % in the {JRC_SRC}, whose investment "
                         "is the starting CAPEX only if you set it so.")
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
            opex_fix = st.number_input(
                "Fixed O&M (M$/yr)", 0.0, 500.0, D["opex_fix_per_yr"].value / 1e6, 0.5,
                help="Staff, maintenance, insurance: costs that do not depend on "
                     f"output. Default: {D['opex_fix_per_yr'].source}.") * 1e6
            c_co2 = st.number_input("CO₂ feed cost ($/t CO₂)", 0.0, 1000.0,
                                    D["c_co2"].value * 1e3, 5.0,
                                    help=f"Default: {D['c_co2'].source}.") / 1e3
            disc = st.number_input(
                "Discount rate (%/yr)", 0.0, 30.0, D["disc_rate"].value * 100, 0.5,
                help="Used with the lifetime to spread the investment over the "
                     "years of production (capital-recovery factor).") / 100
            life = st.number_input(
                "Plant lifetime (yr)", 1.0, 50.0, D["lifetime_yr"].value, 1.0,
                help="Years over which the investment is recovered.")
            e_cap = st.number_input(
                "Capture emissions (kg CO₂/kg product)", 0.0, 5.0,
                D["e_capture"].value, 0.01,
                help="Emissions of capturing the CO₂ you feed, per kg of product. "
                     f"Default: {D['e_capture'].source}.")
            e_proc = st.number_input(
                "Other process emissions (kg CO₂/kg product)", 0.0, 5.0,
                D["e_process"].value, 0.01,
                help="Anything else the plant emits per kg of product. "
                     f"Default: {D['e_process'].source}.")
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
            heat_carbon_intensity=heat_ci, reactor_temperature_k=t_react,
            loop_capex_share=loop_f, capex_scaling_exponent=capex_n,
            capex_reference_per_pass=x_ref) if thermal else Scenario(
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
    _istar = base.evaluate()["breakeven_grid_intensity"]
    if _istar == _istar and 0 < _istar < float("inf"):
        _side = "below" if base.grid_intensity < _istar else "above"
        st.caption(f"Break-even for this scenario: **{_istar:.3f} kg CO₂/kWh**. The "
                   f"electricity is at {base.grid_intensity:.3f}, {_side} it: "
                   + ("the route can remove CO₂." if _side == "below" else
                      "the route emits more CO₂ than it stores."))
    else:
        st.caption("No electricity carbon intensity gives a net removal with "
                   "these inputs.")

    st.subheader("2 · Decision threshold", divider="gray")
    carbon_price_t = st.slider(
        "Carbon price ($/t CO₂)", 0, 3000, 300, 10,
        help="The value of a tonne of CO₂ avoided that the route is judged "
             "against: a carbon tax, an allowance price, a subsidy or an "
             "internal price. Your input — no market value is assumed.")
    carbon_price = carbon_price_t / 1000.0

    st.subheader("3 · Your data, optional", divider="gray")
    ud_csv = desc_up = None
    if not thermal:
        ud_csv = st.file_uploader(
            "Measured catalysts (.csv)", type=["csv"], key="ud_csv",
            help="One row per catalyst: FE, cell voltage, current density. Used on "
                 "the Compare page.")
        if ud_csv is None:
            exm = st.selectbox("…or load example measurements",
                               [NO_EXAMPLE] + list(EXAMPLE_MEASUREMENTS), key="example_meas")
            if exm != NO_EXAMPLE:
                ud_csv = _ExampleFile(EXAMPLE_MEASUREMENTS[exm])
    desc_up = st.file_uploader(
        "Oxide surface descriptors (.csv)", type=["csv"], key="desc",
        help="One row per surface and descriptor, each with its method and "
             "source. Replaces the built-in table on the Oxide screening page, "
             "which has the template.")
    if desc_up is None:
        exd = st.selectbox("…or load an example descriptor table",
                           [NO_EXAMPLE] + list(EXAMPLE_DESCRIPTORS), key="example_desc")
        if exd != NO_EXAMPLE:
            desc_up = _ExampleFile(EXAMPLE_DESCRIPTORS[exd])
    st.caption("Files are processed in memory for this session and are not "
               "stored by the app.")
    for role, up in (("measurements", ud_csv), ("oxide descriptors", desc_up)):
        if up is not None:
            b = up.getvalue()
            files.append({"role": role + (" (bundled example)"
                                          if isinstance(up, _ExampleFile) else ""),
                          "name": up.name,
                          "sha256": sha256_bytes(b), "bytes": len(b)})

auth.account_box(USER_EMAIL)

# The origin of each performance input is tracked so an assumed value can never
# be presented as a predicted one. Nothing in the app predicts them today.
kpi_origin = ({"co2_conversion": "assumed", "selectivity": "assumed",
               "space_time_yield": "assumed"} if thermal else
              {"faradaic_efficiency": "assumed", "cell_voltage": "assumed"})

assessment = assess(base, carbon_price, registry=registry, label=scenario_label,
                    n_mc=40_000, seed=0)

st.session_state["ctx"] = {
    "base": base, "registry": registry, "assessment": assessment,
    "carbon_price": carbon_price, "label": scenario_label,
    "kpi_origin": kpi_origin, "files": files, "warnings": warnings,
    "csv": ud_csv, "descriptors": desc_up, "thermal": thermal,
    "revision": _revision(),
    "grid_region": region_names.get(region_code) if region_code else None,
}

# ================================================================= navigation
from co2dash.report import reaction_key as _rk
is_methanol = thermal and _rk(base) == "methanol_thermal"
page = st.navigation([
    st.Page("app_pages/decision.py", title="Decision", icon=":material/gavel:",
            default=True),
    st.Page("app_pages/guide.py", title="Guide", icon=":material/help:"),
    st.Page("app_pages/economics.py", title="Cost and climate",
            icon=":material/query_stats:"),
    st.Page("app_pages/compare.py", title="Compare options",
            icon=":material/compare_arrows:"),
    st.Page("app_pages/discovery.py", title="Oxide screening",
            icon=":material/science:"),
    *([st.Page("app_pages/pilot.py", title="Pilot data",
               icon=":material/biotech:")] if is_methanol else []),
    *([st.Page("app_pages/yield_model.py", title="Literature models",
               icon=":material/library_books:")] if is_methanol else []),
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
