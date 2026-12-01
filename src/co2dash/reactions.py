"""
Registry of the routes the tool can assess.

A route is a reaction plus the kind of process that runs it. The kind decides
which engine evaluates it:

    electrochemical  techno_economic.Scenario      (faradaic efficiency, voltage)
    thermal          thermal.ThermalScenario       (conversion, selectivity, H2)

and which adsorbates a catalyst model must supply. Nothing here is empirical:
stoichiometry and names only.

The thermal route's descriptors are named dE_*: total-energy differences of a
slab with and without the adsorbate (or the oxygen atom), with no gas-phase
reference. They are not adsorption energies; see descriptors.py.

`descriptors` lists, per route, the surface quantities the descriptor layer
(descriptors.py) asks for. For the thermal oxide route they are the ones present
in the public OC22 data (O, H, OH, CO on oxide slabs; Tran et al., ACS Catal.
2023, doi:10.1021/acscatal.2c05426), which is why they were chosen: a model
trained on OC22 is inside its training domain for them. The carboxyl and formate
intermediates the electrochemical CHE pathway needs are NOT in OC22.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

from .schema import RXN_CO, RXN_FORMATE, RXN_METHANOL, Reaction

ELECTROCHEMICAL = "electrochemical"
THERMAL = "thermal"

# CO2 + 3 H2 -> CH3OH + H2O. No electrons: hydrogen arrives as H2.
RXN_METHANOL_THERMAL = Reaction(
    name="CO2 + 3 H2 -> CH3OH + H2O (thermal)", n_electrons=0,
    molar_mass_prod=0.03204, co2_per_prod_mol=1.0, h2_per_prod_mol=3.0)
# Sabatier methanation and reverse water-gas shift (molar masses 16.043 and
# 28.010 g/mol).
RXN_METHANE_THERMAL = Reaction(
    name="CO2 + 4 H2 -> CH4 + 2 H2O (thermal)", n_electrons=0,
    molar_mass_prod=0.016043, co2_per_prod_mol=1.0, h2_per_prod_mol=4.0)
RXN_CO_THERMAL = Reaction(
    name="CO2 + H2 -> CO + H2O (thermal)", n_electrons=0,
    molar_mass_prod=0.028010, co2_per_prod_mol=1.0, h2_per_prod_mol=1.0)


@dataclass(frozen=True)
class Route:
    key: str                     # stable identifier, used in scenario files
    label: str                   # shown to the user
    kind: str                    # ELECTROCHEMICAL | THERMAL
    reaction: Reaction
    product: str                 # key into defaults.CONVENTIONAL_PRICE
    descriptors: Tuple[str, ...] = ()

    @property
    def h2_per_carbon(self) -> float:
        return self.reaction.h2_per_prod_mol / self.reaction.co2_per_prod_mol


ROUTES: Dict[str, Route] = {r.key: r for r in (
    Route("methanol_thermal", "Methanol, thermal hydrogenation (CO₂ + 3 H₂)",
          THERMAL, RXN_METHANOL_THERMAL, "methanol",
          descriptors=("dE_vacO", "dE_H", "dE_OH", "dE_CO")),
    Route("methane_thermal", "Methane, thermal hydrogenation (CO₂ + 4 H₂)",
          THERMAL, RXN_METHANE_THERMAL, "methane",
          descriptors=("dE_H", "dE_OH", "dE_CO")),
    Route("co_thermal", "CO, reverse water-gas shift (CO₂ + H₂)",
          THERMAL, RXN_CO_THERMAL, "co",
          descriptors=("dE_H", "dE_OH", "dE_CO")),
    Route("co", "CO, electrolysis (2 e⁻)", ELECTROCHEMICAL, RXN_CO, "co",
          descriptors=("E_ads_COOH", "E_ads_CO")),
    Route("formate", "Formate, electrolysis (2 e⁻)", ELECTROCHEMICAL, RXN_FORMATE,
          "formate", descriptors=("E_ads_OCHO",)),
    Route("methanol", "Methanol, electrolysis (6 e⁻)", ELECTROCHEMICAL,
          RXN_METHANOL, "methanol",
          descriptors=("E_ads_COOH", "E_ads_CO", "E_ads_CHO", "E_ads_CH2O",
                       "E_ads_OCH3")),
)}

_ALIASES = {"meoh_thermal": "methanol_thermal", "ch3oh_thermal": "methanol_thermal",
            "methanol-thermal": "methanol_thermal",
            "co2_hydrogenation_methanol": "methanol_thermal"}


def get_route(key: str) -> Route:
    k = str(key).strip().lower()
    k = _ALIASES.get(k, k)
    if k not in ROUTES:
        raise KeyError(f"unknown route '{key}'. Known: {sorted(ROUTES)}")
    return ROUTES[k]


def routes_of_kind(kind: str) -> Dict[str, Route]:
    return {k: r for k, r in ROUTES.items() if r.kind == kind}
