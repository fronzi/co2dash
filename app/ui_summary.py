"""'The scenario being judged': a plain-language summary of the inputs that
the Decision page's question is answered with. Display only; every value is
read from the scenario the app has already built."""
import dataclasses

import streamlit as st

from co2dash.reactions import get_route
from co2dash.report import FIELD_UNITS, reaction_key

NAMES = {
    "co2_conversion": "CO₂ conversion per pass", "selectivity": "Selectivity to product",
    "space_time_yield": "Space-time yield", "catalyst_lifetime_h": "Catalyst lifetime",
    "purge_fraction": "Purge", "pressure_bar": "Loop pressure",
    "reactor_temperature_k": "Reactor temperature",
    "h2_elec_kwh_per_kg": "Electrolysis electricity", "c_h2": "Hydrogen price",
    "h2_carbon_intensity": "Hydrogen carbon intensity", "c_elec": "Electricity price",
    "grid_intensity": "Electricity carbon intensity", "capex_total": "Investment (CAPEX)",
    "annual_production_kg": "Annual production", "opex_fix_per_yr": "Fixed O&M",
    "disc_rate": "Discount rate", "lifetime_yr": "Plant lifetime",
    "c_co2": "CO₂ feed cost", "lcop_conventional": "Conventional product price",
    "release_fraction": "End-of-life release", "e_capture": "Capture emissions",
    "e_process": "Other process emissions", "c_catalyst": "Catalyst price",
    "faradaic_efficiency": "Faradaic efficiency", "cell_voltage": "Cell voltage",
    "heat_kwh_per_kg": "External heat", "c_heat": "Heat price",
    "heat_carbon_intensity": "Heat carbon intensity", "loop_capex_share":
    "Loop share of investment", "capex_scaling_exponent": "Cost-capacity exponent",
    "capex_reference_per_pass": "Carbon per pass the investment was costed for",
}


def _product(base, thermal: bool) -> tuple:
    key = reaction_key(base)
    if thermal and key:
        rt = get_route(key)
        return rt.label, rt.reaction.name.replace(" (thermal)", "")
    names = {"co": "CO by electrolysis (2 e⁻)", "formate": "Formate by electrolysis (2 e⁻)",
             "methanol": "Methanol by electrolysis (6 e⁻)"}
    return names.get(key, "Custom product"), ""


def _origin(c) -> str:
    files = [f for f in c["files"] if f["role"].startswith("scenario")]
    if not files:
        return ("Every value below comes from the sidebar: your assumptions. "
                "Change them there; the answer updates at once.")
    f = files[0]
    if "bundled example" in f["role"]:
        return (f"Every value below comes from the bundled example "
                f"**{f['name']}**. Set the example back to *None* in the sidebar "
                f"to use your own values.")
    return (f"Every value below comes from your scenario file **{f['name']}**; "
            f"each carries a source, listed under *Every input*.")


def _row(label, value) -> str:
    return f"- {label}: **{value}**"


def render_scenario_summary(c) -> None:
    base, thermal, cp_t = c["base"], c["thermal"], c["carbon_price"] * 1000
    title, equation = _product(base, thermal)
    with st.container(border=True):
        st.markdown(f"#### The scenario being judged: {title}")
        if equation:
            pretty = equation.replace("->", "→")
            for raw, sub in (("CH3OH", "CH₃OH"), ("CO2", "CO₂"), ("H2O", "H₂O"),
                             ("CH4", "CH₄"), ("H2", "H₂")):
                pretty = pretty.replace(raw, sub)
            st.caption(f"Reaction: {pretty}")
        st.markdown(
            f"**The question.** Does this plant keep CO₂ out of the atmosphere, "
            f"and does it do so for less than **{cp_t:,.0f} $ per tonne of CO₂** "
            f"(your carbon price)?")
        st.caption(_origin(c))
        cols = st.columns(4)
        with cols[0]:
            st.markdown("**The plant**")
            st.markdown("\n".join([
                _row("Production", f"{base.annual_production_kg / 1e6:,.0f} kt per year"),
                _row("Investment", f"{base.capex_total / 1e6:,.0f} M$"),
                _row("Paid back over", f"{base.lifetime_yr:.0f} years at "
                                       f"{base.disc_rate:.0%}"),
                _row("Fixed running costs", f"{base.opex_fix_per_yr / 1e6:,.1f} M$ per year"),
            ]))
        with cols[1]:
            st.markdown("**The catalyst**" if thermal else "**The electrolyser cell**")
            if thermal:
                lines = [
                    _row("CO₂ converted per pass", f"{base.co2_conversion:.0%}"),
                    _row("of which to product", f"{base.selectivity:.0%}"),
                    _row("Space-time yield", f"{base.space_time_yield:.2f} kg/kg cat/h"),
                    _row("Catalyst lasts", f"{base.catalyst_lifetime_h:,.0f} h"),
                ]
                T = getattr(base, "reactor_temperature_k", 0.0)
                lines.append(_row("Reactor", (f"{T:.0f} K, " if T else "")
                                  + f"{base.pressure_bar:.0f} bar"))
            else:
                lines = [_row("Faradaic efficiency", f"{base.faradaic_efficiency:.0%}"),
                         _row("Cell voltage", f"{base.cell_voltage:.2f} V")]
            st.markdown("\n".join(lines))
        with cols[2]:
            st.markdown("**Energy and hydrogen**")
            lines = []
            if thermal:
                if base.h2_elec_kwh_per_kg > 0:
                    lines.append(_row("Hydrogen", f"made on site, "
                                      f"{base.h2_elec_kwh_per_kg:.1f} kWh per kg H₂"))
                else:
                    lines.append(_row("Hydrogen", f"bought at {base.c_h2:.2f} $/kg, "
                                      f"{base.h2_carbon_intensity:.1f} kg CO₂ per kg H₂"))
            lines.append(_row("Electricity price", f"{base.c_elec:.3f} $/kWh"))
            region = c.get("grid_region")
            lines.append(_row("Electricity carbon intensity",
                              f"{base.grid_intensity:.3f} kg CO₂/kWh"
                              + (f" ({region})" if region else "")))
            st.markdown("\n".join(lines))
        with cols[3]:
            st.markdown("**Market and climate**")
            st.markdown("\n".join([
                _row("Conventional product sells at", f"{base.lcop_conventional:.2f} $/kg"),
                _row("CO₂ bought at", f"{base.c_co2 * 1000:,.0f} $/t"),
                _row("Product carbon released later", f"{base.release_fraction:.0%}"),
                _row("Your carbon price", f"{cp_t:,.0f} $/t CO₂"),
            ]))
        reg = c.get("registry")
        with st.expander("Every input, with its unit and where it comes from",
                         icon=":material/list:"):
            rows = []
            for f in dataclasses.fields(type(base)):
                if f.name in ("molar_mass_prod", "m_co2", "m_h2", "h2_per_carbon",
                              "n_electrons"):
                    continue
                q = reg.entries.get(f.name) if reg is not None else None
                rows.append({"input": NAMES.get(f.name, f.name.replace("_", " ")),
                             "value": float(getattr(base, f.name)),
                             "unit": FIELD_UNITS.get(f.name, ""),
                             "source": (q.source if q is not None and q.source
                                        else "your input (sidebar)" if reg is None
                                        else "not stated in the file")})
            st.dataframe(rows, hide_index=True, width="stretch")
            st.caption("Stoichiometry (molar mass, kg CO₂ and H₂ per kg of product) "
                       "follows from the reaction and is not listed.")
