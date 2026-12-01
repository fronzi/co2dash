# Oxide surface descriptors from a public model: benchmark, values, and a negative result

Everything here was computed in this project on 2026-11-21/22. Scripts are in
`pipelines/`; raw outputs in `results/oc22_benchmark/` and
`results/oxide_descriptors/`; the protocol, written before any result, in
`results/oxide_descriptor_experiment_PREREGISTRATION_2026-11-21.md`.

## 1. Can a public model be trusted for adsorption on oxides?

**Reference.** OC22 IS2RE-total (Tran et al., ACS Catal. 13, 3066 (2023),
CC BY 4.0), validation splits. 400 pairs of an adsorbate+slab system and its
clean slab, 40 per adsorbate and split, drawn with a fixed seed from 1172
usable pairs. `val_id`: materials present in OC22 training; `val_ood`: not.

**Quantity.** dE = E(adsorbate+slab) − E(slab) on the DFT-relaxed geometries,
model against DFT. "Centred" = after removing the mean error per adsorbate,
which is the error that matters when surfaces are compared for one adsorbate.

| split | adsorbate | UMA MAE | UMA RMSE | UMA ρ | MACE MAE | MACE RMSE | MACE ρ |
|---|---|---|---|---|---|---|---|
| val_id | H | 0.12 | 0.21 | 1.00 | 0.39 | 0.53 | 0.95 |
| val_id | O | 0.19 | 0.59 | 1.00 | 0.43 | 0.73 | 0.97 |
| val_id | OH | 0.20 | 0.50 | 0.99 | 0.49 | 0.68 | 0.96 |
| val_id | CO | 0.08 | 0.12 | 0.98 | 0.29 | 0.39 | 0.86 |
| val_id | H2O | 0.07 | 0.13 | 0.99 | 0.25 | 0.40 | 0.96 |
| val_ood | H | 0.22 | 0.48 | 0.97 | 0.46 | 0.70 | 0.85 |
| val_ood | O | 0.23 | 0.59 | 0.95 | 0.54 | 0.86 | 0.92 |
| val_ood | OH | 0.14 | 0.25 | 0.98 | 0.42 | 0.59 | 0.91 |
| val_ood | CO | 0.20 | 0.30 | 0.99 | 0.60 | 0.92 | 0.88 |
| val_ood | H2O | 0.21 | 0.40 | 0.93 | 0.45 | 0.74 | 0.82 |

Centred errors in eV; ρ is the Spearman rank correlation. UMA = UMA-S-1.2.1,
task oc22, single precision (FAIR Chemistry License). MACE = MACE-MPA-0 medium
(MIT), trained on bulk crystals only. Total energy per atom: UMA MAE
0.003 eV, MACE 0.037 eV.
All 400 pairs were evaluated with both models.

**Gate fixed in advance:** centred MAE below 0.30 eV and ρ above 0.70 on
`val_ood`. UMA passes for every adsorbate. MACE passes for none.

**Reading.**
- UMA's error roughly doubles from seen to unseen materials. A customer's oxide
  will usually be unseen.
- UMA's RMSE is well above its MAE (H 0.48 against 0.22; O 0.59 against 0.23):
  most surfaces are right to 0.1–0.2 eV and a few are wrong by much more. The
  gate was set on the MAE; it would have failed on the RMSE for H, O and H2O.
- MACE ranks surfaces usefully (ρ 0.82–0.92) but is off by about half an eV.
- Not verified: which OC22 splits entered UMA's training. The table follows the
  dataset's official split.

**What the benchmark does not test:** geometries relaxed by the model; removal
of an oxygen atom; any particular oxide or facet.

## 2. The descriptor table

Nine oxides, chosen because they appear in the measured-catalyst data. Bulk:
lowest-energy Materials Project entry. Surface: among two low-index facets
fixed in advance, the termination with the lowest model surface energy.
Adsorbates on a supercell at least 8 Å wide, top sites, bottom half of the slab
fixed. Values in eV, lowest over the sites tried.

| oxide | MP id | facet | symmetric slab | dE_vacO | dE_H | dE_OH | dE_CO |
|---|---|---|---|---|---|---|---|
| Al2O3 | mp-1143 | (0 1 2) | yes | 10.350 | -3.370 | -11.435 | -15.492 |
| CeO2 | mp-20194 | (1 1 1) | yes | 6.673 | -4.827 | -8.807 | not bound |
| Fe3O4 | mp-19306 | (0 0 1) | no | 7.065 | -4.468 | -11.763 | -16.236 |
| Ga2O3 | mp-886 | (0 0 1) | yes | 7.871 | -4.114 | -8.686 | not bound |
| In2O3 | mp-22598 | (1 1 1) | no | 6.854 | -4.975 | -9.713 | -14.987 |
| SiO2 | mp-7000 | (0 0 1) | yes | 7.296 | -5.987 | -11.000 | -15.792 |
| TiO2 | mp-390 | (1 0 1) | yes | 9.635 | -3.175 | -10.929 | -15.228 |
| ZnO | mp-2133 | (1 0 0) | yes | 7.758 | -3.807 | -9.374 | -15.104 |
| ZrO2 | mp-2858 | (1 1 1) | no | 10.564 | -3.333 | -9.321 | -15.168 |

File: `results/oxide_descriptors/uma-s-1p2p1-oc22_v2/descriptor_table_exported.csv` (moved out of `data/public/` on 2026-12-01: the app now uses only the OC22 DFT table).

**These are not adsorption energies.** Each is a total-energy difference with no
gas-phase reference, offset by one unknown constant per column. Compare values
down a column. Do not compare columns, and do not quote a value as an
adsorption or vacancy-formation energy.

**Limits.**
- One facet, one termination, clean and stoichiometric. For ZrO2, In2O3 and
  Fe3O4 no symmetric stoichiometric slab exists under the first rule; a
  fallback (two faces that may differ, top face used) was added and recorded
  before their values existed.
- "not bound": CO moved more than 2.8 Å from the surface on relaxation.
- The model's relaxed bulk volume exceeds the Materials Project value by 1.7 to
  6.6% (SiO2 6.6%, Fe3O4 5.6%, ZnO 4.7%, Ga2O3 4.1%). The oc22 task is meant for
  surfaces; this is one more reason to distrust absolute values.
- SiO2: a cleaved, clean quartz face with bare oxygens. Real silica is
  hydroxylated. Its dE_H describes a surface that does not exist in a reactor.
- CeO2, Fe3O4 and reduced surfaces in general: the model is given no spin or
  charge information. Vacancy values are unbenchmarked.
- Three relaxations did not converge (ZrO2 two, In2O3 one) and are excluded.
- Cross-check done: none against DFT for these surfaces. CeO2(111) surface
  energy 0.70 J/m² looks plausible; it was not compared with a cited value.

## 3. Do the descriptors improve the yield model? No.

Data: Suvarna et al. 2022, 1234 measurements, 109 publications; 1160 rows
contain at least one described oxide. Model, seed and folds as in
`docs/PERFORMANCE_MODEL.md`.

**Primary test, unseen publication** (success: R² up by at least 0.05, MAE down,
in at least 4 of 5 folds).

| fold | R² baseline | R² + descriptors | MAE baseline | MAE + descriptors |
|---|---|---|---|---|
| 1 | -0.174 | -0.177 | 0.505 | 0.502 |
| 2 | 0.334 | 0.346 | 0.422 | 0.421 |
| 3 | 0.180 | 0.186 | 0.354 | 0.353 |
| 4 | 0.341 | 0.360 | 0.351 | 0.349 |
| 5 | 0.333 | 0.363 | 0.362 | 0.350 |

Mean R² 0.203 → 0.215 (+0.013); MAE 0.399 → 0.395.
Up in 4 of 5 folds. **Not a success:** the gain is a quarter of
the threshold. (The mean of per-fold R² is 0.20; the pooled value quoted in
PERFORMANCE_MODEL.md is 0.27. Same predictions, different averaging.)

**Secondary test, unseen oxide** (success: descriptors-without-identity, A,
beat the baseline, B, for at least 6 of 9 oxides). MAE in log10 units.

| oxide held out | rows | A | B | lower |
|---|---|---|---|---|
| ZnO | 541 | 0.507 | 0.406 | B |
| ZrO2 | 344 | 0.321 | 0.306 | B |
| Al2O3 | 226 | 0.364 | 0.414 | A |
| CeO2 | 140 | 0.310 | 0.320 | A |
| SiO2 | 81 | 0.440 | 0.467 | A |
| TiO2 | 47 | 0.340 | 0.362 | A |
| Ga2O3 | 15 | 0.774 | 0.671 | B |
| In2O3 | 329 | 0.401 | 0.399 | B |
| Fe3O4 | 10 | 0.608 | 0.758 | A |

A wins 5 of 9. **Not a success.** The wins are on the oxides with few
rows and are small; on ZnO, the largest group, the descriptors are clearly
worse (0.51 against 0.41).

**Conclusion.** With these descriptors, on this dataset, there is no evidence
that surface descriptors help predict the yield of a catalyst the model has
not seen. This was the outcome expected in the protocol for the primary test.
The secondary test, the one that could have shown transfer, is also negative.

**Why it may have failed, none of it tested here:**
- nine oxides give nine distinct descriptor vectors; a forest can learn very
  little about a continuous relation from nine points;
- one ideal facet is a poor proxy for a supported, promoted, working catalyst;
- the between-laboratory scatter of the yield (a factor of about 2.5) is larger
  than any signal these descriptors could carry;
- the model error on unseen oxides (0.2 eV, with outliers) is not small next to
  the spread between oxides in some columns.

**What would be a fairer test:** catalysts from ONE laboratory, measured the
same way, each with its own computed surface.
