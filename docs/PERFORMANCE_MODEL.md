# Literature yield model: what it is and how far to trust it

Reproduce: `python -c "from co2dash.performance import evaluate; print(evaluate())"`
(about 20 s). Recorded results: `results/sty_model_evaluation_2026-11-21.json`.
`tests/test_performance.py` recomputes them and fails if they drift.

## Task

Predict log10 of the methanol space-time yield (mg MeOH per g catalyst per hour)
from what a paper reports: catalyst family, loading, supports, promoter,
calcination, BET area, and the test temperature, pressure, GHSV and H2/CO2.
Intended use: a first estimate for a catalyst of a known family, before any
measurement. It interpolates published measurements. It contains no chemistry.

## Data

Suvarna, Araújo & Pérez-Ramírez, Appl. Catal. B 315, 121530 (2022); Zenodo
doi:10.5281/zenodo.6541445, CC BY 4.0. 1234 rows from 109 publications:
Cu 707, In2O3 317, Pd 142, ZnO-ZrO2 68. Used unmodified, all rows kept.

## Model

Random forest (300 trees, minimum leaf 2), fixed seed. The hyperparameters were
chosen before looking at any held-out score and were not tuned. Baselines: the
median of the training data, and a ridge regression on the same features.

## Results (held-out, log10 units)

| held out | model | R² | mean abs. error | within a factor 2 |
|---|---|---|---|---|
| random 5-fold | median | −0.02 | 0.50 | 40% |
| random 5-fold | linear | 0.68 | 0.27 | 65% |
| random 5-fold | forest | **0.87** | 0.15 | 87% |
| by publication | median | −0.05 | 0.51 | 39% |
| by publication | linear | 0.31 | 0.39 | 50% |
| by publication | forest | **0.27** | 0.40 | 53% |
| by family | median | −0.05 | 0.51 | 39% |
| by family | linear | −0.22 | 0.54 | 35% |
| by family | forest | **0.05** | 0.48 | 40% |

Unseen family, forest: Cu R² −0.25 (bias −0.32), In2O3 0.18 (bias +0.14),
Pd 0.27, ZnO-ZrO2 0.30.

## Reading

- **The random split reproduces the accuracy the original paper reports
  (R² above 0.85). It does not measure prediction for a new catalyst.** A paper
  contributes a median of 9 rows from one rig and one catalyst series. A random
  split puts some on each side, and the forest recognises the series.
- **For a catalyst from an unseen publication, R² is 0.27.** The typical error
  is a factor of 2.5 (10^0.40); about half the predictions are within a factor
  of 2. The forest is no better than the linear model here (0.27 against 0.31):
  its advantage on the random split was memorisation.
- **For an unseen catalyst family the model has no skill** (R² 0.05). It must
  not be used to rank chemistries it was not trained on.
- It still beats quoting the median (mean error 0.40 against 0.51), so it
  carries some information about conditions: temperature, pressure, space
  velocity.

## Prediction interval

Split-conformal on by-publication out-of-fold residuals. Half-width 0.94 in
log10, a factor of 8.7 either way. Coverage on held-out publications: 89.5%
against a nominal 90% (Cu 91%, In2O3 87%, Pd 84%, ZnO-ZrO2 100%). The interval is
honest and wide. It is one width for every input.

## From yield to per-pass conversion

`x = STY · V_m / (GHSV · y_CO2 · M)` with `y_CO2 = 1/(1 + H2/CO2)`, assuming no
inert gas in the feed and GHSV at 273.15 K and 1 atm. The dataset states
neither. Three rows give x > 1, so the assumptions fail for some rows. The
median over the data is 3.5%.

## Limits

- Published data over-represent catalysts that worked.
- Laboratory tests are differential or near-differential reactors at one space
  velocity. A per-pass value does not transfer to a plant loop.
- No stability, no deactivation, no selectivity: the dataset has yield only.
- Descriptors such as "family" and "support" hide preparation details that
  change the result by more than the model's error.
- The app shows the estimate. It does not feed it into the verdict.

## What would improve it

More publications per family, and features that describe the active site
instead of the recipe. Surface descriptors could be such features, but only for
catalysts that have both a measured yield and a computed surface: that table
does not exist yet.
