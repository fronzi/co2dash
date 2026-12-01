"""
Thermocatalytic CO2 hydrogenation: catalyst KPIs -> cost and climate indicators.

The electrochemical engine (techno_economic.py) maps faradaic efficiency and
cell voltage to electricity use. A thermal route has different levers, so it has
its own model here, with the SAME outputs (LCOP, net abatement, MAC) so that the
decision layer, the Monte-Carlo and the reports work unchanged.

All quantities are per kg of product unless a name says otherwise. The model is
currency-agnostic: every price must be in one currency.

MODEL (a level-0 synthesis loop, not a flowsheet)
-------------------------------------------------
Catalyst levers: per-pass CO2 conversion X, selectivity to product S, space-time
yield, catalyst lifetime. Loop levers: purge fraction xi, pressure.

  x      = X * S                      carbon to product per pass
  Y      = x / (x + xi (1 - x))       overall yield of the loop      (1)
  feed   = stoichiometric / Y         for CO2 and for H2             (2)
  n_rec  = (1 + nu)(1 - x)(1 - xi)/x  mol recycled gas per mol product,
                                      nu = mol H2 per mol C fed      (3)

(1) follows from a steady-state carbon balance on a reactor + separator +
recycle with a purge: reactor inlet N, product xN, recycled (1-xi)(1-x)N, fresh
feed N[x + xi(1-x)].

ASSUMPTIONS, each of which can be wrong
  * LUMPED CARBON. CO made by the reverse water-gas shift is recycled and is
    treated as unconverted carbon with the same per-pass conversion x. Hence the
    selectivity enters only through x: a low selectivity costs recycle, not
    feed. This is how a recycle loop behaves when CO is recycled; it is wrong
    for a once-through reactor.
  * STOICHIOMETRIC FEED. H2 is fed at nu mol per mol C and is lost only through
    the purge, so the H2 yield equals the carbon yield.
  * ONE PURGE. Other losses (dissolved gas in the crude product, a second flash)
    are not modelled, so Y is an upper bound for a real plant.
  * NO EQUILIBRIUM CHECK. Nothing stops X from exceeding the thermodynamic
    equilibrium conversion at the chosen temperature and pressure. Temperature
    is not an input because nothing here depends on it.
  * COMPRESSION is ideal-gas, isothermal, divided by an efficiency:
        w = R T ln(p2/p1) / eta        per mol                        (4)
    for the two fresh feeds (to the loop pressure) and for the recycle (across
    the loop pressure drop). It is GROSS electricity: heat integration, steam
    turbines driven by reaction heat and power recovered from the purge are not
    modelled, and they can remove most of it in an integrated plant.
  * PROCESS HEAT is not derived. Distillation and feed preheating need heat,
    and the reaction releases heat; whether the plant is a net importer depends
    on heat integration, which is not modelled. External heat is an input
    (heat_kwh_per_kg, with its price and carbon intensity), zero by default.
  * NOT MODELLED: cooling water, water by-product disposal, catalyst
    deactivation kinetics (lifetime is a number you enter).

CLIMATE BALANCE
  net = (1 - phi) m_CO2,stoich - I_grid * e_elec - eps_H2 * m_H2,feed
        - I_heat * q_heat - e_capture - e_process
Carbon lost in the purge returns to the atmosphere as the CO2 it was; it earns
no credit and is not counted as an extra emission.

Validation against a published plant: examples/validate_thermal_jrc2016.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from .techno_economic import (J_PER_KWH, capital_recovery_factor,
                              marginal_abatement_cost_array)

R_GAS = 8.314462618       # J/(mol K), exact in the 2019 SI


# --------------------------------------------------------------- loop algebra
def carbon_per_pass(co2_conversion, selectivity):
    """x = X * S, clipped to (0, 1]."""
    return np.clip(np.clip(np.asarray(co2_conversion, float), 0.0, 1.0)
                   * np.clip(np.asarray(selectivity, float), 0.0, 1.0), 1e-6, 1.0)


def loop_yield(x, purge_fraction):
    """Overall yield of a recycle loop with one purge, eq. (1)."""
    x = np.clip(np.asarray(x, float), 1e-6, 1.0)
    xi = np.clip(np.asarray(purge_fraction, float), 0.0, 1.0)
    return x / (x + xi * (1.0 - x))


def recycle_mol_per_mol_product(x, purge_fraction, h2_per_carbon):
    """Moles of gas recycled per mole of product, eq. (3)."""
    x = np.clip(np.asarray(x, float), 1e-6, 1.0)
    xi = np.clip(np.asarray(purge_fraction, float), 0.0, 1.0)
    return (1.0 + h2_per_carbon) * (1.0 - x) * (1.0 - xi) / x


def isothermal_work_j_per_mol(p_in_bar, p_out_bar, temperature_k, efficiency):
    """Eq. (4). Zero when the gas is already at or above the target pressure."""
    ratio = np.maximum(np.asarray(p_out_bar, float) / np.maximum(p_in_bar, 1e-9), 1.0)
    return R_GAS * temperature_k * np.log(ratio) / np.clip(efficiency, 1e-3, 1.0)


def compression_kwh_per_kg(x, purge_fraction, h2_per_carbon, molar_mass_prod,
                           pressure_bar, p_feed_co2_bar, p_feed_h2_bar,
                           loop_pressure_drop_bar, compression_temperature_k,
                           compressor_efficiency) -> Dict[str, np.ndarray]:
    """Gross compression electricity, split into fresh feed and recycle."""
    y = loop_yield(x, purge_fraction)
    w_feed = (isothermal_work_j_per_mol(p_feed_co2_bar, pressure_bar,
                                        compression_temperature_k, compressor_efficiency)
              + h2_per_carbon * isothermal_work_j_per_mol(
                  p_feed_h2_bar, pressure_bar, compression_temperature_k,
                  compressor_efficiency)) / y
    dp = np.clip(loop_pressure_drop_bar, 0.0, 0.999 * np.asarray(pressure_bar, float))
    w_rec = (recycle_mol_per_mol_product(x, purge_fraction, h2_per_carbon)
             * isothermal_work_j_per_mol(pressure_bar - dp, pressure_bar,
                                         compression_temperature_k,
                                         compressor_efficiency))
    k = 1.0 / (molar_mass_prod * J_PER_KWH)
    return {"feed": w_feed * k, "recycle": w_rec * k}


# ------------------------------------------------------------------ scenario
# Purchased-equipment cost of a 5 kt/day CO2-to-methanol plant (electrolyser
# and capture excluded), million EUR 2018: J. Nyari et al., "Techno-economic
# barriers of an industrial-scale methanol CCU-plant", J. CO2 Util. 39 (2020)
# 101166, doi:10.1016/j.jcou.2020.101166, Appendix Table A4 (open-access copy,
# Aalto University repository, read 2026-12-02). Total 60.49 (the paper: 60.5).
NYARI_2020_PEC_MEUR = {"heat exchanger network": 19.34, "distillation columns": 4.68,
                       "compressors": 17.95, "flash separators": 0.42,
                       "reactor": 16.43, "gas furnace": 1.67}
_PEC_TOTAL = sum(NYARI_2020_PEC_MEUR.values())
# Share of the investment that grows with the gas flow through the reactor:
# the reactor alone (lower) or reactor, compressors, heat-exchanger network and
# flash separators (upper; part of the compression is CO2 feed compression,
# which does not depend on the catalyst). Shares of PEC; equal to shares of the
# investment only if installation factors are uniform, as assumed here.
LOOP_SHARE_LOW = NYARI_2020_PEC_MEUR["reactor"] / _PEC_TOTAL
LOOP_SHARE_HIGH = (NYARI_2020_PEC_MEUR["reactor"] + NYARI_2020_PEC_MEUR["compressors"]
                   + NYARI_2020_PEC_MEUR["heat exchanger network"]
                   + NYARI_2020_PEC_MEUR["flash separators"]) / _PEC_TOTAL


def capex_effective(capex_total, x, loop_share, exponent, x_ref):
    """Investment at carbon-per-pass x when part of it scales with the gas
    flow through the reactor.

        CAPEX(x) = CAPEX_ref * [(1 - f) + f * (x_ref / x)^n]

    f is the share of the investment in the synthesis loop (reactor, recycle
    compressor, loop heat exchangers), costed at carbon per pass x_ref. For a
    published plant it lies between LOOP_SHARE_LOW (0.27, reactor only) and
    LOOP_SHARE_HIGH (0.89) of the synthesis plant's investment, electrolyser
    excluded (Nyari et al. 2020, above). The gas
    flow through the reactor per unit of product is proportional to 1/x, so
    that part scales as (x_ref/x)^n with the cost-capacity exponent n; 0.6 is
    the 'six-tenths' rule usually attributed to R. Williams Jr., Chemical
    Engineering, December 1947 (volume and page not verified here); published
    exponents span roughly 0.3 to 0.85. f and x_ref come from the user's own
    cost estimate: with f = 0 or x_ref = 0 the investment does not depend on
    the catalyst (the earlier behaviour). Inerts, purge composition and
    equipment minimum sizes are ignored.
    """
    f = np.clip(loop_share, 0.0, 1.0)
    use = (f > 0) & (x_ref > 0)
    ratio = np.where(use, np.asarray(x_ref, float) / np.maximum(x, 1e-9), 1.0)
    return capex_total * np.where(use, (1.0 - f) + f * ratio ** exponent, 1.0)


@dataclass
class ThermalScenario:
    # --- reaction (from stoichiometry) ---
    molar_mass_prod: float          # kg/mol
    m_co2: float                    # kg CO2 fixed in 1 kg product (stoichiometric)
    m_h2: float                     # kg H2 in 1 kg product (stoichiometric)
    h2_per_carbon: float            # mol H2 fed per mol CO2 fed
    # --- catalyst performance (the levers research can move) ---
    co2_conversion: float           # per pass, fraction
    selectivity: float              # to the product, fraction of converted CO2
    space_time_yield: float         # kg product / (kg catalyst h)
    catalyst_lifetime_h: float      # h on stream before replacement
    # --- loop and compression ---
    purge_fraction: float           # fraction of the recycle gas purged
    pressure_bar: float             # loop pressure
    p_feed_co2_bar: float           # pressure at which CO2 is delivered
    p_feed_h2_bar: float            # pressure at which H2 is delivered
    loop_pressure_drop_bar: float   # what the recycle compressor makes up
    compression_temperature_k: float
    compressor_efficiency: float    # isothermal efficiency, fraction
    e_elec_other: float             # kWh/kg, plant electricity not modelled above
    h2_elec_kwh_per_kg: float       # kWh per kg H2 made on site (0: H2 purchased)
    # --- plant economics ---
    capex_total: float
    annual_production_kg: float
    opex_fix_per_yr: float
    disc_rate: float
    lifetime_yr: float
    c_co2: float                    # per kg CO2
    c_elec: float                   # per kWh
    c_h2: float                     # per kg H2 purchased (0: made on site)
    c_catalyst: float               # per kg catalyst
    lcop_conventional: float        # per kg product
    # --- environment ---
    grid_intensity: float           # kg CO2/kWh
    h2_carbon_intensity: float      # kg CO2e per kg H2 purchased
    e_capture: float                # kg CO2/kg product
    e_process: float                # kg CO2/kg product
    release_fraction: float         # phi
    other_variable_cost: float = 0.0   # per kg product; negative = by-product credit
    heat_kwh_per_kg: float = 0.0       # external process heat, kWh(th)/kg product
    c_heat: float = 0.0                # per kWh(th)
    heat_carbon_intensity: float = 0.0  # kg CO2 per kWh(th)
    reactor_temperature_k: float = 0.0  # 0 = not given; sets the equilibrium limit
    # Investment that depends on the catalyst (see capex_effective). 0 = none.
    loop_capex_share: float = 0.0       # share of capex_total in the synthesis loop
    capex_scaling_exponent: float = 0.6  # cost ~ capacity^n (six-tenths rule)
    capex_reference_per_pass: float = 0.0  # carbon per pass capex_total was costed at

    ROUTE = "thermal"

    # -- one implementation, scalar or array ---------------------------------
    def _evaluate_array(self, overrides: Optional[dict] = None) -> dict:
        ov = overrides or {}

        def g(name):
            return ov[name] if name in ov else getattr(self, name)

        x = carbon_per_pass(g("co2_conversion"), g("selectivity"))
        y = loop_yield(x, g("purge_fraction"))
        m_co2_feed = g("m_co2") / y
        m_h2_feed = g("m_h2") / y
        comp = compression_kwh_per_kg(
            x, g("purge_fraction"), g("h2_per_carbon"), g("molar_mass_prod"),
            g("pressure_bar"), g("p_feed_co2_bar"), g("p_feed_h2_bar"),
            g("loop_pressure_drop_bar"), g("compression_temperature_k"),
            g("compressor_efficiency"))
        e_h2 = np.maximum(g("h2_elec_kwh_per_kg"), 0.0) * m_h2_feed
        e_elec = comp["feed"] + comp["recycle"] + g("e_elec_other") + e_h2

        capex = capex_effective(g("capex_total"), x, g("loop_capex_share"),
                                g("capex_scaling_exponent"),
                                g("capex_reference_per_pass"))
        sty = np.maximum(g("space_time_yield"), 1e-9)
        life = np.maximum(g("catalyst_lifetime_h"), 1e-9)
        crf = capital_recovery_factor(self.disc_rate, self.lifetime_yr)
        terms = {
            "capital": capex * crf / g("annual_production_kg"),
            "fixed_om": g("opex_fix_per_yr") / g("annual_production_kg"),
            "co2_feed": g("c_co2") * m_co2_feed,
            "electricity": g("c_elec") * e_elec,
            "hydrogen": g("c_h2") * m_h2_feed,
            "catalyst": g("c_catalyst") / (sty * life),
            "heat": g("c_heat") * g("heat_kwh_per_kg") + 0.0 * y,
            "other_variable": g("other_variable_cost") + 0.0 * y,
        }
        cost = sum(terms.values())
        fixed_emissions = (g("h2_carbon_intensity") * m_h2_feed
                           + g("heat_carbon_intensity") * g("heat_kwh_per_kg")
                           + g("e_capture") + g("e_process"))
        stored = (1.0 - g("release_fraction")) * g("m_co2")
        net = stored - g("grid_intensity") * e_elec - fixed_emissions
        mac = marginal_abatement_cost_array(cost, g("lcop_conventional"), net)
        with np.errstate(divide="ignore", invalid="ignore"):
            istar = np.where(e_elec > 0, (stored - fixed_emissions) / e_elec, np.inf)
        return {"e_elec_kwh_per_kg": e_elec,
                "lcop_usd_per_kg": cost,
                "net_abatement_kg_per_kg": net,
                "mac_usd_per_kg_co2": mac,
                "mac_usd_per_tonne_co2": mac * 1000.0,
                "breakeven_grid_intensity": istar,
                "overall_yield": y,
                "carbon_per_pass": x,
                "co2_feed_kg_per_kg": m_co2_feed,
                "h2_feed_kg_per_kg": m_h2_feed,
                "e_compression_feed_kwh_per_kg": comp["feed"] + 0.0 * y,
                "e_compression_recycle_kwh_per_kg": comp["recycle"],
                "e_h2_onsite_kwh_per_kg": e_h2,
                "recycle_mol_per_mol_product": recycle_mol_per_mol_product(
                    x, g("purge_fraction"), g("h2_per_carbon")),
                "_cost_terms": terms}

    def evaluate(self) -> dict:
        out = self._evaluate_array()
        return {k: float(v) for k, v in out.items() if not k.startswith("_")}

    # -- what the route-agnostic layers ask for ------------------------------
    def cost_terms(self) -> Dict[str, float]:
        """The terms of the LCOP sum, per kg of product. They add up to LCOP."""
        return {k: float(v) for k, v in self._evaluate_array()["_cost_terms"].items()}

    def co2_feed_per_kg(self) -> float:
        return float(self._evaluate_array()["co2_feed_kg_per_kg"])
