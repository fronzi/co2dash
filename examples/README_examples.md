# co2dash — example files (what to load where)

| File | Load in… | What it is | Provenance |
|---|---|---|---|
| `scenario_co_real.yaml` | Sidebar → "Load tier-tagged scenario (YAML)" | A full, sourced CO2→CO scenario (performance + economics + environment) | Literature / public databases; every field carries a tier + source |
| `your_data_example.csv` | Tab "Your data" | Six real Ag→CO experiments (measured FE, voltage, current density) | Osorio-Tejada et al. 2024, Table 2 (public) |
| ACS Catalysis HEA `.xlsx` (`cs2c03675_si_002.xlsx`) | Sidebar → "Real DFT descriptors" → tabs "Calibration" / "Active learning" | DFT adsorption energies (*CO/*CHO/*COOH) on FeCoNiCuMo HEA | ACS Catalysis 2023 SI — download from Figshare (NOT bundled: it is third-party data) |

Notes
- The YAML and CSV here are public/synthetic and safe to ship as demo assets.
- The HEA .xlsx is third-party data: users download it themselves from Figshare
  (ACS Catalysis, article cs2c03675). Do not commit it to the repo.
- "Your data" fills any economics you didn't provide with sourced literature
  defaults, marked "default: <source>" vs "user".

## Thermal methanol on oxides: examples written by `make_example_inputs.py`

The table above describes the earlier electrolysis and alloy examples. These
six files are for the current app. `python examples/make_example_inputs.py`
rewrites them and prints the outcomes below.

**Scenarios** — sidebar, "Load a scenario file". All three are the plant of
Pérez-Fortes & Tzimas, JRC EUR 27629 EN (2016); only the electricity changes.
Prices are EUR 2014 as published. Verdicts at a carbon price of 300 per tonne.

| File | What changes | Verdict | Net CO₂ (kg/kg) | Median abatement cost (per t) |
|---|---|---|---|---|
| `example_SCENARIO_thermal_A_EU-grid.yaml` | EU average grid, 0.213 kg CO₂/kWh (Ember 2025 review) | Not climate-positive | −1.17 | not meaningful (9% of cases remove CO₂) |
| `example_SCENARIO_thermal_B_wind_published-price.yaml` | onshore wind, 0.011 kg/kWh (IPCC AR5 median); published price | Not feasible at this price | +1.24 | 801 |
| `example_SCENARIO_thermal_C_wind_HYPOTHETICAL-cheap-power.yaml` | onshore wind and a **hypothetical** electricity price of 0.030 per kWh | Feasible | +1.24 | 169 |

The price in file C is a what-if input, not a quoted price. The files hold
plain numbers, so on loading every value is treated as an estimate with a 40%
spread; the probabilities reflect that, not a measured uncertainty.

**Oxide descriptor tables** — sidebar, "Oxide surface descriptors (.csv)". Every
row is copied unchanged from the table computed in this project with a public
model (`data/public/oxide_descriptors_uma-s-1p2p1-oc22_v2.csv`). The files
differ only in which rows they contain.

| File | Rows | Surfaces | Complete for the thermal route |
|---|---|---|---|
| `example_DESCRIPTORS_A_complete_surfaces.csv` | 28 | 7 | 7 |
| `example_DESCRIPTORS_B_active_oxides.csv` (In₂O₃, ZnO, ZrO₂) | 12 | 3 | 3 |
| `example_DESCRIPTORS_C_benchmarked_only.csv` (no oxygen-vacancy rows) | 25 | 9 | 0 |

The values are total-energy differences without a gas-phase reference, not
adsorption energies, and they did not improve the yield model
(`docs/OXIDE_DESCRIPTORS.md`). They exercise the screening page; they do not
rank catalysts.
