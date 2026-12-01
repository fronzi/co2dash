"""
Chemical-equilibrium limit of the per-pass conversion (ideal gas).

WHY
    The catalyst-headroom bound used a per-pass conversion of 1. Equilibrium
    caps it: no catalyst can convert more CO2 to methanol in one pass than
    thermodynamics allows at the reactor temperature and pressure. This module
    computes that cap from tabulated thermodynamic data; nothing is fitted.

DATA (gas phase; standard state 1 bar)
    CO2, H2, CO, H2O, CH4: Shomate coefficients from the NIST Chemistry WebBook
        (NIST Standard Reference Database 69), species pages read 2026-12-01,
        https://webbook.nist.gov/ (IDs C124389, C1333740, C630080, C7732185,
        C74828). The H2O gas fit starts at 500 K: below 500 K it is used
        outside its stated range (flagged).
    CH3OH: S. S. Chen, R. C. Wilhoit, B. J. Zwolinski, "Thermodynamic properties
        of normal and deuterated methanols", J. Phys. Chem. Ref. Data 6, 105
        (1977), doi:10.1063/1.555545, Table 4 (ideal gas, 1 atm, cal and kcal),
        and its enthalpy of formation at 298.15 K, -48.06 kcal/mol. Converted
        with 1 cal = 4.184 J; entropy moved from 1 atm to 1 bar by
        + R ln(1.01325). Values between the tabulated temperatures (100 K apart)
        are interpolated with a cubic spline.

METHOD
    G_i(T) = [DfH_i(298.15) + H_i(T) - H_i(298.15)] - T S_i(T), the convention
    of the NIST Shomate tables (elements cancel in any balanced reaction).
    K(T) = exp(-DrG / RT). Ideal-gas mixture at total pressure P, no fugacity
    corrections, single reactor pass, feed of CO2 and H2 only (no CO, inerts or
    product in the feed). Two cases:
      'methanol only'   CO2 + 3 H2 = CH3OH + H2O alone: the most a perfectly
                        selective catalyst could reach. Used as the bound.
      'with RWGS'       also CO2 + H2 = CO + H2O: what full equilibrium gives.

LIMITS
    Ideal gas at 50-100 bar is an approximation; the size and sign of the
    fugacity correction are not computed here. A recycle loop feeds CO and
    inerts back to the reactor, which changes the equilibrium; this is the
    fresh-feed case. Not compared with a published equilibrium table: checked
    for internal consistency (van 't Hoff), for the reaction enthalpies at
    298.15 K implied by the same data, and for the directions Le Chatelier
    requires (tests/test_equilibrium.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np

R = 8.314462618                    # J/(mol K)
CAL = 4.184                        # J per cal
P0_BAR = 1.0

# Shomate: Cp = A + B t + C t^2 + D t^3 + E/t^2, t = T/1000; H - H298 = A t +
# B t^2/2 + C t^3/3 + D t^4/4 - E/t + F - Hc (kJ/mol); S = A ln t + B t +
# C t^2/2 + D t^3/3 - E/(2 t^2) + G (J/mol K). Hc is the 'H' row (= DfH298).
# (Tmin, Tmax, A, B, C, D, E, F, G, Hc)
SHOMATE: Dict[str, List[Tuple[float, ...]]] = {
    "CO2": [(298.0, 1200.0, 24.99735, 55.18696, -33.69137, 7.948387, -0.136638,
             -403.6075, 228.2431, -393.5224)],
    "H2": [(298.0, 1000.0, 33.066178, -11.363417, 11.432816, -2.772874, -0.158558,
            -9.980797, 172.707974, 0.0)],
    "CO": [(298.0, 1300.0, 25.56759, 6.096130, 4.054656, -2.671301, 0.131021,
            -118.0089, 227.3665, -110.5271)],
    "H2O": [(500.0, 1700.0, 30.09200, 6.832514, 6.793435, -2.534480, 0.082139,
             -250.8810, 223.3967, -241.8264)],
    "CH4": [(298.0, 1300.0, -0.703029, 108.4773, -42.52157, 5.862788, 0.678565,
             -76.84376, 158.7163, -74.87310)],
}

# Chen, Wilhoit & Zwolinski (1977), Table 4, CH3OH ideal gas:
# T (K), S (cal/mol K, 1 atm), H - H0 (kcal/mol)
CHEN_T = (273.15, 298.15, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0, 1000.0,
          1100.0, 1200.0, 1300.0, 1400.0, 1500.0)
CHEN_S = (56.38, 57.29, 57.35, 60.63, 63.59, 66.35, 68.95, 71.40, 73.72, 75.91,
          78.00, 79.98, 81.87, 83.67, 85.39)
CHEN_H = (2.474, 2.733, 2.753, 3.894, 5.224, 6.742, 8.429, 10.267, 12.236, 14.323,
          16.512, 18.792, 21.151, 23.580, 26.071)
CHEN_DFH298_KCAL = -48.06

REACTIONS = {          # stoichiometry, products positive
    "methanol": {"CO2": -1, "H2": -3, "CH3OH": 1, "H2O": 1},
    "rwgs": {"CO2": -1, "H2": -1, "CO": 1, "H2O": 1},
    "methane": {"CO2": -1, "H2": -4, "CH4": 1, "H2O": 2},
}


def _block(species: str, T: float) -> Tuple[float, ...]:
    blocks = SHOMATE[species]
    for b in blocks:
        if b[0] <= T <= b[1]:
            return b
    return blocks[0] if T < blocks[0][0] else blocks[-1]


def in_range(species: str, T: float) -> bool:
    if species == "CH3OH":
        return CHEN_T[0] <= T <= CHEN_T[-1]
    return any(b[0] <= T <= b[1] for b in SHOMATE[species])


def h_s(species: str, T: float) -> Tuple[float, float]:
    """(H in J/mol on the DfH298 convention, S in J/mol K at 1 bar)."""
    if species == "CH3OH":
        from scipy.interpolate import CubicSpline
        S = CubicSpline(CHEN_T, CHEN_S)(T) * CAL + R * math.log(1.01325)
        Hrel = (CubicSpline(CHEN_T, CHEN_H)(T) - CHEN_H[1]) * 1000.0 * CAL
        return CHEN_DFH298_KCAL * 1000.0 * CAL + float(Hrel), float(S)
    _, _, A, B, C, D, E, F, G, Hc = _block(species, T)
    t = T / 1000.0
    dh = A * t + B * t ** 2 / 2 + C * t ** 3 / 3 + D * t ** 4 / 4 - E / t + F - Hc
    s = A * math.log(t) + B * t + C * t ** 2 / 2 + D * t ** 3 / 3 - E / (2 * t ** 2) + G
    return (Hc + dh) * 1000.0, s


def gibbs(species: str, T: float) -> float:
    h, s = h_s(species, T)
    return h - T * s


def reaction_thermo(reaction: str, T: float) -> Dict[str, float]:
    """DrH, DrS, DrG (J/mol, J/mol K) and K at T, standard state 1 bar."""
    nu = REACTIONS[reaction]
    dh = sum(v * h_s(k, T)[0] for k, v in nu.items())
    ds = sum(v * h_s(k, T)[1] for k, v in nu.items())
    dg = dh - T * ds
    return {"dH": dh, "dS": ds, "dG": dg, "K": math.exp(-dg / (R * T))}


@dataclass
class Equilibrium:
    temperature_k: float
    pressure_bar: float
    h2_co2: float
    co2_conversion: float          # fraction of fed CO2 converted
    methanol_per_co2: float        # carbon to methanol per CO2 fed (= X * S)
    selectivity: float             # methanol / converted CO2
    case: str
    warnings: Tuple[str, ...] = ()


def _warnings(T: float, species) -> Tuple[str, ...]:
    out = [f"{s}: {T:.0f} K is outside the range of its tabulated data"
           for s in species if not in_range(s, T)]
    return tuple(out)


def methanol_equilibrium(T: float, P_bar: float, h2_co2: float = 3.0,
                         with_rwgs: bool = False) -> Equilibrium:
    """Single-pass equilibrium from a CO2/H2 feed (1 mol CO2, h2_co2 mol H2)."""
    from scipy.optimize import brentq
    if T <= 0 or P_bar <= 0 or h2_co2 <= 0:
        raise ValueError("temperature, pressure and H2/CO2 must be positive")
    K1 = reaction_thermo("methanol", T)["K"]
    K2 = reaction_thermo("rwgs", T)["K"] if with_rwgs else 0.0
    p = P_bar / P0_BAR
    eps = 1e-12

    def moles(x1, x2):
        n = {"CO2": 1 - x1 - x2, "H2": h2_co2 - 3 * x1 - x2, "CH3OH": x1,
             "H2O": x1 + x2, "CO": x2}
        return n, sum(n.values())

    def f1(x1, x2):
        n, nt = moles(x1, x2)
        q = (n["CH3OH"] * n["H2O"] * nt ** 2) / (n["CO2"] * n["H2"] ** 3 * p ** 2)
        return math.log(max(q, 1e-300)) - math.log(K1)

    def x1_given(x2):
        hi = min(1 - x2, (h2_co2 - x2) / 3.0) - eps
        if hi <= eps:
            return 0.0
        return brentq(lambda x: f1(x, x2), eps, hi)

    if not with_rwgs:
        x1, x2 = x1_given(0.0), 0.0
    else:
        def f2(x2):
            x1 = x1_given(x2)
            n, _ = moles(x1, x2)
            q = n["CO"] * n["H2O"] / (n["CO2"] * n["H2"])
            return math.log(max(q, 1e-300)) - math.log(K2)
        hi = min(1.0, h2_co2) - eps
        lo = eps
        x2 = brentq(f2, lo, hi - 1e-9) if f2(lo) < 0 < f2(hi - 1e-9) else lo
        x1 = x1_given(x2)
    conv = x1 + x2
    return Equilibrium(T, P_bar, h2_co2, conv, x1, x1 / conv if conv > 0 else 0.0,
                       "with RWGS" if with_rwgs else "methanol only",
                       _warnings(T, ("CO2", "H2", "CH3OH", "H2O")
                                 + (("CO",) if with_rwgs else ())))


def methane_equilibrium(T: float, P_bar: float, h2_co2: float = 4.0) -> Equilibrium:
    """CO2 + 4 H2 = CH4 + 2 H2O alone, single pass, ideal gas."""
    from scipy.optimize import brentq
    K = reaction_thermo("methane", T)["K"]
    p = P_bar / P0_BAR
    eps = 1e-12

    def f(x):
        n = {"CO2": 1 - x, "H2": h2_co2 - 4 * x, "CH4": x, "H2O": 2 * x}
        nt = sum(n.values())
        q = n["CH4"] * n["H2O"] ** 2 * nt ** 2 / (n["CO2"] * n["H2"] ** 4 * p ** 2)
        return math.log(max(q, 1e-300)) - math.log(K)
    x = brentq(f, eps, min(1.0, h2_co2 / 4.0) - eps)
    return Equilibrium(T, P_bar, h2_co2, x, x, 1.0, "methane only",
                       _warnings(T, ("CO2", "H2", "CH4", "H2O")))


def rwgs_equilibrium(T: float, P_bar: float, h2_co2: float = 1.0) -> Equilibrium:
    """CO2 + H2 = CO + H2O alone (pressure-independent for ideal gas)."""
    K = reaction_thermo("rwgs", T)["K"]
    # x^2 / ((1-x)(r-x)) = K
    a, b, c = 1 - K, K * (1 + h2_co2), -K * h2_co2
    if abs(a) < 1e-14:
        x = -c / b
    else:
        disc = math.sqrt(b * b - 4 * a * c)
        roots = [(-b + disc) / (2 * a), (-b - disc) / (2 * a)]
        x = next(r for r in roots if 0 <= r <= min(1.0, h2_co2))
    return Equilibrium(T, P_bar, h2_co2, x, x, 1.0, "CO only",
                       _warnings(T, ("CO2", "H2", "CO", "H2O")))


def equilibrium_sweep(T_values, P_bar: float, h2_co2: float = 3.0):
    """Methanol-only and with-RWGS conversions over temperature, for plots."""
    rows = []
    for T in T_values:
        a = methanol_equilibrium(float(T), P_bar, h2_co2)
        b = methanol_equilibrium(float(T), P_bar, h2_co2, with_rwgs=True)
        rows.append({"T_K": float(T), "methanol_only": a.methanol_per_co2,
                     "with_rwgs_methanol": b.methanol_per_co2,
                     "with_rwgs_co2_conversion": b.co2_conversion})
    return rows


_ = np  # numpy is used by callers through this module's sweep output
