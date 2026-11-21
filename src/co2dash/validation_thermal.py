"""
Check of the thermal engine against one published plant.

SOURCE
    M. Perez-Fortes and E. Tzimas, "Techno-economic and environmental evaluation
    of CO2 utilisation for fuel production. Synthesis of methanol and formic
    acid", JRC Science for Policy Report EUR 27629 EN, 2016.
    https://publications.jrc.ec.europa.eu/repository/handle/JRC99380
    Values below are from its Table 2, Table 3, Table 12 and section 3.4, read
    from the PDF on 2026-11-21. Prices are EUR 2014 and are used as they are:
    the engine is currency-agnostic and nothing is converted.

WHAT IS AND IS NOT CHECKED
    The plant is a CHEMCAD flowsheet. This engine is a mass balance. So:

    prediction   the loop-yield formula, from the published per-pass conversion
                 and purge. Nothing fitted.
    validation   the hydrogen feed, the two climate balances and the variable
                 cost, computed by the engine from the published inputs. ONE
                 quantity is imposed first: the purge fraction is set so that
                 the overall yield equals the published 94 % (a calibration of
                 one parameter, because the real plant has losses the one-purge
                 model does not have). The checked quantities are not used to
                 set it.
    comparison   the ideal compression work against the published net
                 electricity. They are different quantities; the gap is reported,
                 not judged.

    The reference is a simulation, not a measurement: agreement shows the
    accounting is the same, not that either describes a real plant.
"""
from __future__ import annotations

import dataclasses
from typing import Dict, List

from .reactions import get_route
from .thermal import (ThermalScenario, carbon_per_pass,
                      isothermal_work_j_per_mol, loop_yield)
from .techno_economic import J_PER_KWH

SOURCE = ("Perez-Fortes & Tzimas, JRC Science for Policy Report EUR 27629 EN "
          "(2016), Tables 2, 3, 12 and section 3.4")

# ---- published values (t per t MeOH, MWh per t MeOH, EUR 2014) --------------
JRC = {
    "inlet_co2": 1.460,                 # Table 2
    "outlet_o2": 1.592,                 # Table 2 (electrolysis by-product)
    "inlet_h2o": 1.990,                 # Table 2
    "cooling_water": 92.26,             # Table 3
    "elec_total": 11.954,               # Table 2
    "elec_without_electrolyser": 0.177, # Table 2
    "co2_conv_per_pass": 0.22,          # Table 2, CO2convR
    "co2_to_meoh_per_pass": 0.21,       # section 3.4, 'around 21 %'
    "co2_conv_overall": 0.94,           # Table 2, CO2convP
    "purge_fraction": 0.01,             # section 3.4, split fraction of recycle
    "co2_used_renewable": 1.280,        # Table 2, renewable electrolyser
    "net_co2_grid_electrolysis": -4.70, # section 3.5 text, EU-grid electrolyser
    "grid_factor": 0.508,               # tCO2/MWh, average European system
    "capex_per_t_per_yr": 1281.77,      # Table 3
    "capex_total": 565e6,               # Table 2
    "vcp_per_t": 1120.45,               # Table 3
    "fcp_per_t": 70.44,                 # Table 3
    "fcp_per_yr": 31e6,                 # Table 2
    "hours_per_yr": 8000.0,             # section 2
    "catalyst_t": 44.5,                 # section 3.4, renewed once a year
    "p_h2_feed_bar": 30.0,              # section 3.4
    "p_co2_feed_bar": 1.0,              # section 3.4
    "p_loop_bar": 78.0,                 # section 3.4 (H2 compressed to 78 bar)
    "t_intercool_k": 311.15,            # section 3.4, 'about 38 C after each cooler'
    # Table 12 prices
    "price_co2": 38.4, "price_water": 1.0, "price_cooling_water": 0.025,
    "price_elec_mwh": 95.09, "price_o2": 54.2, "price_meoh": 350.0,
    "price_catalyst_kg": 95.2,
}

M_H2, M_O2 = 2.016e-3, 31.998e-3        # kg/mol


def derived() -> Dict[str, float]:
    """Quantities the report does not print but that follow from it."""
    cap_t = JRC["capex_total"] / JRC["capex_per_t_per_yr"]          # t/yr
    h2_fed = JRC["outlet_o2"] * 2.0 * M_H2 / M_O2                   # t H2/t MeOH
    return {
        "capacity_t_per_yr": cap_t,
        "h2_fed": h2_fed,
        "electrolysis_kwh_per_kg_h2": (JRC["elec_total"]
                                       - JRC["elec_without_electrolyser"]) / h2_fed,
        "space_time_yield": cap_t / JRC["hours_per_yr"] / JRC["catalyst_t"],
    }


def jrc_scenario() -> ThermalScenario:
    """The published plant as a ThermalScenario, in EUR 2014.

    The compression sub-model is switched off (feeds delivered at loop pressure,
    no pressure drop) and the published NET electricity is entered instead,
    because the plant drives its CO2 compressors with steam from reaction heat.
    """
    rt = get_route("methanol_thermal")
    r, d = rt.reaction, derived()
    x = float(carbon_per_pass(JRC["co2_conv_per_pass"],
                              JRC["co2_to_meoh_per_pass"] / JRC["co2_conv_per_pass"]))
    y_pub = r.kg_co2_per_kg_prod / JRC["inlet_co2"]
    purge_eff = x * (1.0 - y_pub) / (y_pub * (1.0 - x))     # the ONE calibrated input
    other = (JRC["inlet_h2o"] * JRC["price_water"]
             + JRC["cooling_water"] * JRC["price_cooling_water"]
             - JRC["outlet_o2"] * JRC["price_o2"]) / 1000.0  # EUR/kg MeOH
    q_kg = d["capacity_t_per_yr"] * 1000.0
    return ThermalScenario(
        molar_mass_prod=r.molar_mass_prod, m_co2=r.kg_co2_per_kg_prod,
        m_h2=r.kg_h2_per_kg_prod, h2_per_carbon=rt.h2_per_carbon,
        co2_conversion=JRC["co2_conv_per_pass"],
        selectivity=JRC["co2_to_meoh_per_pass"] / JRC["co2_conv_per_pass"],
        space_time_yield=d["space_time_yield"],
        catalyst_lifetime_h=JRC["hours_per_yr"],
        purge_fraction=purge_eff, pressure_bar=JRC["p_loop_bar"],
        p_feed_co2_bar=JRC["p_loop_bar"], p_feed_h2_bar=JRC["p_loop_bar"],
        loop_pressure_drop_bar=0.0, compression_temperature_k=JRC["t_intercool_k"],
        compressor_efficiency=1.0, e_elec_other=JRC["elec_without_electrolyser"],
        h2_elec_kwh_per_kg=d["electrolysis_kwh_per_kg_h2"],
        capex_total=JRC["capex_total"], annual_production_kg=q_kg,
        opex_fix_per_yr=JRC["fcp_per_yr"], disc_rate=0.08, lifetime_yr=20.0,
        c_co2=JRC["price_co2"] / 1000.0, c_elec=JRC["price_elec_mwh"] / 1000.0,
        c_h2=0.0, c_catalyst=JRC["price_catalyst_kg"],
        lcop_conventional=JRC["price_meoh"] / 1000.0,
        # renewable electrolyser: its electricity carries no emissions. The
        # engine has one grid intensity, so that case is run with the
        # electrolysis electricity removed from the climate balance below.
        grid_intensity=JRC["grid_factor"], h2_carbon_intensity=0.0,
        e_capture=0.0, e_process=0.0, release_fraction=0.0,
        other_variable_cost=other)


def _row(kind, quantity, unit, published, model, note=""):
    rel = (model - published) / abs(published) if published else float("nan")
    return {"kind": kind, "quantity": quantity, "unit": unit,
            "published": published, "model": model, "rel_diff": rel, "note": note}


def validate_jrc2016() -> List[Dict[str, object]]:
    """Run every check. Each row: kind, quantity, unit, published, model,
    rel_diff, note. Nothing is asserted here; tests set the tolerances."""
    rt = get_route("methanol_thermal")
    r, d = rt.reaction, derived()
    rows = []

    # 1) prediction: loop yield from per-pass numbers, nothing fitted
    x = JRC["co2_to_meoh_per_pass"]
    rows.append(_row("prediction", "overall carbon yield of the loop", "fraction",
                     JRC["co2_conv_overall"], float(loop_yield(x, JRC["purge_fraction"])),
                     "one-purge model; the plant also loses gas in a second flash "
                     "and in the crude product, so the model is an upper bound"))

    s = jrc_scenario()
    ev = s.evaluate()

    # 2) hydrogen feed, against the O2 leaving the electrolyser
    rows.append(_row("validation", "H2 fed", "t/t MeOH", d["h2_fed"],
                     ev["h2_feed_kg_per_kg"],
                     "published value derived from outlet O2 (2 H2 per O2); tests "
                     "the assumption that H2 and carbon yields are equal"))

    # 3) climate balance, electrolyser on the average European grid
    rows.append(_row("validation", "net CO2, grid-powered electrolyser", "t CO2/t MeOH",
                     JRC["net_co2_grid_electrolysis"], ev["net_abatement_kg_per_kg"]))

    # 4) climate balance, renewable electrolyser: only non-electrolysis
    #    electricity carries the grid factor
    net_ren = (s.m_co2 - JRC["grid_factor"] * s.e_elec_other)
    s_ren = dataclasses.replace(s, h2_elec_kwh_per_kg=0.0)
    assert abs(s_ren.evaluate()["net_abatement_kg_per_kg"] - net_ren) < 1e-12
    rows.append(_row("validation", "CO2 used, renewable electrolyser", "t CO2/t MeOH",
                     JRC["co2_used_renewable"],
                     s_ren.evaluate()["net_abatement_kg_per_kg"]))

    # 5) total electricity (reproduced by construction of the electrolysis term;
    #    listed so the reader sees it is consistent, not as evidence)
    rows.append(_row("consistency", "electricity, total", "MWh/t MeOH",
                     JRC["elec_total"], ev["e_elec_kwh_per_kg"],
                     "by construction: electrolysis kWh/kg H2 is derived from it"))

    # 6) variable cost of production
    t = s.cost_terms()
    vcp = (t["co2_feed"] + t["electricity"] + t["hydrogen"] + t["catalyst"]
           + t["other_variable"]) * 1000.0
    rows.append(_row("validation", "variable cost of production", "EUR/t MeOH",
                     JRC["vcp_per_t"], vcp,
                     "CO2, electricity, water, cooling water, catalyst, minus the "
                     "O2 credit, at Table 12 prices"))
    rows.append(_row("consistency", "fixed cost of production", "EUR/t MeOH",
                     JRC["fcp_per_t"], t["fixed_om"] * 1000.0,
                     "capacity is derived from the rounded CAPEX, 565 MEUR"))

    # 7) comparison: ideal minimum feed compression vs published net electricity
    y = ev["overall_yield"]
    w = (isothermal_work_j_per_mol(JRC["p_co2_feed_bar"], JRC["p_loop_bar"],
                                   JRC["t_intercool_k"], 1.0)
         + rt.h2_per_carbon * isothermal_work_j_per_mol(
             JRC["p_h2_feed_bar"], JRC["p_loop_bar"], JRC["t_intercool_k"], 1.0)) / y
    rows.append(_row("comparison", "feed compression, ideal isothermal minimum "
                     "vs published NET plant electricity", "MWh/t MeOH",
                     JRC["elec_without_electrolyser"],
                     float(w) / (r.molar_mass_prod * J_PER_KWH),
                     "not the same quantity: the plant drives its CO2 compressors "
                     "with steam turbines and recovers power from the purge"))
    return rows


def format_table(rows: List[Dict[str, object]]) -> str:
    out = ["| kind | quantity | unit | published | model | difference |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['kind']} | {r['quantity']} | {r['unit']} | "
                   f"{r['published']:.4g} | {r['model']:.4g} | {r['rel_diff']:+.2%} |")
    return "\n".join(out)
