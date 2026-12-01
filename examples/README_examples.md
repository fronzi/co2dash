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
| `example_SCENARIO_thermal_D_wind_HYPOTHETICAL-mid-price-power.yaml` | onshore wind and a **hypothetical** electricity price of 0.045 per kWh | Marginal | +1.24 | 313 |
| `example_SCENARIO_thermal_C_wind_HYPOTHETICAL-cheap-power.yaml` | onshore wind and a **hypothetical** electricity price of 0.030 per kWh | Feasible | +1.24 | 169 |

The prices in files C and D are what-if inputs, not quoted prices. The files hold
plain numbers, so on loading every value is treated as an estimate with a 40%
spread; the probabilities reflect that, not a measured uncertainty.

**Oxide descriptor tables** — sidebar, "Oxide surface descriptors (.csv)". Every
row is copied unchanged from the DFT table extracted from OC22
(`data/public/oc22_dft_surface_table.csv`, `docs/OC22_DFT_TABLE.md`). The files
differ only in which rows they contain.

| File | What it holds | Rows | Surfaces |
|---|---|---|---|
| `example_DESCRIPTORS_A_Zn-Zr_oxides.csv` | oxides of Zn and/or Zr only | 117 | 63 |
| `example_DESCRIPTORS_B_Ga-containing_CO-H-OH.csv` | oxides containing Ga; dE_CO, dE_H, dE_OH | 181 | 152 |
| `example_DESCRIPTORS_C_binary_oxides_CO.csv` | dE_CO on every binary oxide | 216 | 216 |

The values are total-energy differences without a gas-phase reference, not
adsorption energies, and descriptors of this kind did not improve the yield
model. They exercise the screening page; they do not rank catalysts.
