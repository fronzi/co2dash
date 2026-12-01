"""Equilibrium limit and catalyst-dependent investment: internal consistency,
data provenance checks and the directions thermodynamics requires."""
import dataclasses
import math

import numpy as np
import pytest

from co2dash.equilibrium import (CAL, CHEN_DFH298_KCAL, h_s, methane_equilibrium,
                                 methanol_equilibrium, reaction_thermo, rwgs_equilibrium)
from co2dash.headroom import equilibrium_limit, ideal_catalyst
from co2dash.thermal import capex_effective
from co2dash.validation_thermal import jrc_scenario


def test_methanol_data_reproduce_the_tabulated_point():
    """Chen et al. (1977) Table 4 at 298.15 K: S = 57.29 cal/mol K (1 atm)."""
    h, s = h_s("CH3OH", 298.15)
    assert h == pytest.approx(CHEN_DFH298_KCAL * 1000 * CAL)
    assert s == pytest.approx(57.29 * CAL + 8.314462618 * math.log(1.01325), abs=1e-6)


def test_reaction_enthalpies_at_298_follow_from_the_sourced_formation_enthalpies():
    """DfH298 (kJ/mol): CO2 -393.5224, H2O(g) -241.8264, CO -110.5271 (NIST
    Shomate H rows), CH3OH(g) -48.06 kcal (Chen 1977)."""
    meoh = CHEN_DFH298_KCAL * CAL - 241.8264 + 393.5224
    # 0.01 kJ/mol: the H2O gas fit starts at 500 K and returns H(298.15) - H298
    # = 0.003 kJ/mol instead of 0 when extrapolated
    assert reaction_thermo("methanol", 298.15)["dH"] / 1000 == pytest.approx(meoh, abs=1e-2)
    assert reaction_thermo("rwgs", 298.15)["dH"] / 1000 == pytest.approx(
        -110.5271 - 241.8264 + 393.5224, abs=1e-2)


@pytest.mark.parametrize("reaction, tol", [("rwgs", 1e-4), ("methanol", 5e-3),
                                           ("methane", 1e-4)])
def test_van_t_hoff_consistency(reaction, tol):
    """d lnK / dT = DrH / RT^2. The methanol data are splined in H and S
    separately, so they are consistent to about 0.5 %, not exactly."""
    T, d = 540.0, 0.5
    lnk = lambda t: math.log(reaction_thermo(reaction, t)["K"])   # noqa: E731
    lhs = (lnk(T + d) - lnk(T - d)) / (2 * d) * 8.314462618 * T * T
    assert lhs == pytest.approx(reaction_thermo(reaction, T)["dH"], rel=tol)


def test_le_chatelier_directions():
    lo_T = methanol_equilibrium(500.0, 50.0).methanol_per_co2
    hi_T = methanol_equilibrium(560.0, 50.0).methanol_per_co2
    hi_P = methanol_equilibrium(560.0, 100.0).methanol_per_co2
    assert lo_T > hi_T and hi_P > hi_T                 # exothermic, fewer moles
    # RWGS is endothermic and pressure-independent (ideal gas)
    assert rwgs_equilibrium(900.0, 1.0).co2_conversion > rwgs_equilibrium(700.0, 1.0).co2_conversion
    assert rwgs_equilibrium(800.0, 1.0).co2_conversion == pytest.approx(
        rwgs_equilibrium(800.0, 50.0).co2_conversion)
    assert methane_equilibrium(573.0, 10.0).co2_conversion > methane_equilibrium(773.0, 10.0).co2_conversion


def test_full_equilibrium_never_gives_more_methanol_than_methanol_only():
    for T in (480.0, 520.0, 560.0):
        a = methanol_equilibrium(T, 70.0).methanol_per_co2
        b = methanol_equilibrium(T, 70.0, with_rwgs=True)
        assert b.methanol_per_co2 <= a + 1e-9
        assert b.co2_conversion >= b.methanol_per_co2


def test_jrc_plant_is_below_equilibrium_over_the_usual_window():
    """The published plant converts about 21 % of the CO2 to methanol per pass
    at 78 bar. Its reactor temperature is not in our record of the report, so
    this checks consistency over 480-540 K only."""
    for T in (480.0, 510.0, 540.0):
        assert 0.21 < methanol_equilibrium(T, 78.0).methanol_per_co2


def test_h2o_below_its_fitted_range_is_flagged():
    assert methanol_equilibrium(480.0, 50.0).warnings
    assert not methanol_equilibrium(520.0, 50.0).warnings


def test_ideal_catalyst_respects_the_equilibrium_limit():
    s = dataclasses.replace(jrc_scenario(), reactor_temperature_k=523.0)
    lim = equilibrium_limit(s)
    assert lim["available"] and not lim["scenario_exceeds"]
    ideal = ideal_catalyst(s)
    assert ideal.co2_conversion == pytest.approx(lim["x_max"]) and ideal.selectivity == 1.0
    assert not equilibrium_limit(jrc_scenario())["available"]       # no temperature given
    over = dataclasses.replace(s, co2_conversion=0.6, selectivity=1.0)
    assert equilibrium_limit(over)["scenario_exceeds"]


def test_capex_scaling():
    assert capex_effective(100.0, 0.2, 0.0, 0.6, 0.2) == pytest.approx(100.0)   # off
    assert capex_effective(100.0, 0.2, 0.4, 0.6, 0.0) == pytest.approx(100.0)   # no reference
    assert capex_effective(100.0, 0.2, 0.4, 0.6, 0.2) == pytest.approx(100.0)   # at reference
    assert capex_effective(100.0, 0.4, 0.4, 0.6, 0.2) == pytest.approx(60 + 40 * 0.5 ** 0.6)
    x = np.array([0.1, 0.2, 0.4])
    c = capex_effective(100.0, x, 0.5, 0.6, 0.2)
    assert c[0] > c[1] > c[2]


def test_capex_scaling_reaches_the_cost():
    base = dataclasses.replace(jrc_scenario(), loop_capex_share=0.4,
                               capex_reference_per_pass=0.21)
    better = dataclasses.replace(base, co2_conversion=0.40, selectivity=1.0)
    off = dataclasses.replace(better, loop_capex_share=0.0)
    assert better.cost_terms()["capital"] < off.cost_terms()["capital"]


def test_loop_share_comes_from_the_cited_table():
    from co2dash.thermal import LOOP_SHARE_HIGH, LOOP_SHARE_LOW, NYARI_2020_PEC_MEUR
    assert sum(NYARI_2020_PEC_MEUR.values()) == pytest.approx(60.49, abs=1e-9)
    assert LOOP_SHARE_LOW == pytest.approx(16.43 / 60.49)
    assert LOOP_SHARE_HIGH == pytest.approx((16.43 + 17.95 + 19.34 + 0.42) / 60.49)
