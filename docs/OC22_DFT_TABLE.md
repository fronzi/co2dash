# OC22 DFT descriptor table: 3,032 oxides without a calculation

File: `data/public/oc22_dft_surface_table.csv` (default table on the *Oxide
screening* page). Built by `pipelines/build_oc22_dft_table.py` from the OC22
IS2RE-total data already used for the model benchmark. Full record, summary
and every excluded relaxation: `results/oc22_dft_table_2026-12-01/`.

## Source and licence

R. Tran et al., *The Open Catalyst 2022 (OC22) dataset and challenges for oxide
electrocatalysts*, ACS Catal. 13, 3066 (2023), doi:10.1021/acscatal.2c05426.
Data under CC BY 4.0: redistribution and commercial use allowed with
attribution. DFT settings (PBE+U and the rest) are those of the OC22 authors;
they were not re-checked here.

## Quantity

`dE_X = E(X + slab) − E(slab)`, eV, both DFT-relaxed total energies of the
same slab. No gas-phase reference: it differs from an adsorption energy by one
constant per adsorbate. Values compare down one descriptor (across surfaces),
never across descriptors. Same definition as the UMA table and the benchmark.

## Rules (fixed before the table was inspected)

- Splits train, val_id, val_ood; one adsorbate of the nine OC22 kinds.
- Clean slab of the same slab id present with an energy; atoms checked element
  by element (slab + adsorbate).
- Excluded from the table, kept in the full record: adsorbate further than
  3.0 Å from every slab atom (desorbed); multi-atom adsorbate no longer
  connected under ASE natural cutoffs × 1.25 (dissociated). Surface
  reconstruction and adsorbate migration are not checked.
- One value per clean slab and adsorbate: the lowest over the unflagged sites
  OC22 sampled (one site for 15,032 of 15,162 values).

## Counts

| step | number |
|---|---|
| records read | 51,294 |
| single-adsorbate systems of the nine kinds | 19,799 |
| kept | 15,292 |
| excluded: clean slab missing | 1,112 |
| excluded: dissociated | 2,505 (OOH 1,341, H2O 793, O2 200) |
| excluded: desorbed | 789 (CO 528, O2 157) |
| excluded: atoms do not match | 100 |
| values in the table | 15,162 |
| surfaces (clean slabs) | 9,085 |
| bulk materials | 3,032 (341 hypothetical, not in Materials Project) |

Checks: the 400 pairs of the earlier benchmark, built by a separate script,
have identical dE (difference 0.0 eV). `tests/test_oc22_dft_table.py`.

## Limits

- **Selection by OC22.** The oxides, facets and sites are those OC22 chose.
  Several common catalysts have no values (In₂O₃, CeO₂, Fe₃O₄, TiO₂ anatase,
  SiO₂ among the nine computed earlier). Most compositions are ternary.
- **One site.** A value is usually one sampled site, not the most stable one.
- **Exclusions bias the table.** Removing desorbed CO removes surfaces that
  bind CO weakly; removing dissociated OOH and H2O removes surfaces where they
  split. Read a missing value as "not in the table", not "weak" or "strong".
- **No oxygen vacancy**, so no surface is complete for the thermal route's
  four descriptors.
- **No link to performance.** Descriptors of this kind did not improve the
  literature yield model (`docs/OXIDE_DESCRIPTORS.md`).

## Comparison with the UMA table

Not possible in a useful way. Of the nine oxides computed with UMA, seven
bulks are in OC22, but only one surface and descriptor coincide (ZnO (1 0 0),
dE_OH: UMA −9.37 eV, OC22 −12.26 eV), and the slab termination, size and
site differ, so the 2.9 eV gap says nothing about the model. The model's
accuracy is the benchmark in `docs/OXIDE_DESCRIPTORS.md`.
