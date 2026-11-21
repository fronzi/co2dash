# Do surface descriptors improve the yield model? Protocol fixed in advance

Written 2026-11-21, before any descriptor value was computed and before any
model was run on the benchmark. Code revision at the time: 6e05fe2 plus
uncommitted 0.4.0 work. The criteria are the author's (the assistant's)
proposal; the project owner may change them, but only before the results exist,
and a change is recorded here with its date.

## Question

Does adding computed surface descriptors of a catalyst's oxide components to
the literature yield model reduce its error on catalysts it has not seen?

## Gate 1: is the descriptor source trustworthy at all?

A model's values for an adsorbate enter the experiment only if, on the OC22
benchmark set (`results/oc22_benchmark/benchmark_set.json`, 400 pairs, fixed
seed), for that adsorbate on the **val_ood** split:

- centred MAE of dE below 0.30 eV, and
- Spearman rank correlation with DFT above 0.70.

A model that fails for an adsorbate does not supply that descriptor. If no
model passes for any adsorbate, the experiment stops here and that is the
result. The thresholds are conventions chosen in advance, not literature
values.

Not covered by the gate, and stated with any result: the benchmark uses
DFT-relaxed geometries; it has no oxygen-vacancy energies; it says nothing
about a specific oxide or facet.

## Data and features

- Measurements: Suvarna et al. 2022 (1234 rows, 109 publications), unmodified.
- Oxides to describe, taken from the dataset before looking at any result:
  ZnO, ZrO2, Al2O3, CeO2, SiO2, TiO2, Ga2O3, In2O3, Fe3O4.
- Each oxide: its lowest-energy polymorph in the Materials Project, one
  low-index facet, chosen and recorded before computing. One facet per oxide
  is a crude stand-in for a real catalyst; this is a known weakness.
- Descriptor features per row: the descriptors of support 1, of support 2, and
  of the active oxide for the In2O3 and ZnO-ZrO2 families. Missing = a flag.

## Tests

Same data, seed, forest and folds as `co2dash.performance.evaluate`.

**Primary (unseen publication).** Baseline features against baseline +
descriptors, by-publication 5-fold. Success: R² rises by at least 0.05 and the
mean absolute error falls, with the sign of the change the same in at least 4
of the 5 folds.
Expectation, stated in advance: little or no change. The descriptors are a
fixed function of the oxide's identity, which the baseline already has as a
category. A forest cannot learn anything from them that it could not learn
from the category, except by sharing strength across similar oxides.

**Secondary (unseen oxide).** Hold out all rows containing one oxide, in turn.
Model A: no oxide identity, descriptors only. Model B: the baseline, for which
the held-out oxide is an unknown category. Success: A has the lower mean
absolute error for at least 6 of the 9 oxides.
This is the test that can actually show transfer.

## What will be reported

Every number, whichever way it goes, with the per-fold and per-oxide values.
If Gate 1 fails, the gate result. No threshold is moved after the fact.

## Amendment 1, 2026-11-21 23:59 (procedure only; criteria unchanged)

Gate 1 result, known when this was written: UMA-S-1.2.1 (task oc22) passes for
H, O, OH, CO and H2O; MACE-MPA-0 passes for none. Descriptors come from UMA.

The descriptor run produced values for 6 of the 9 oxides. For ZrO2, In2O3 and
Fe3O4 the slab rule (symmetric and stoichiometric termination) found nothing:
symmetrising removes atoms and leaves no stoichiometric slab for these cells.
No descriptor of these three oxides existed when this was written, and the
yield experiment had not been run.

Change: for an oxide with no symmetric stoichiometric slab, non-symmetrised
stoichiometric non-polar slabs are allowed. Their two faces can differ; the
descriptors are those of the top face. These oxides are flagged in every table.
The six oxides already computed are not recomputed. The success criteria of
both tests are unchanged.
