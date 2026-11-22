# Literature yield model: what it is and how far to trust it

> **Correction, 2026-11-22. Read this first.** The "by publication" rows in the
> tables below come from ONE partition of the publications into five folds
> (scikit-learn `GroupKFold`, version 1.7.2). That partition changes with the
> library version, and the score changes with it: the conversion model scored
> R² 0.22 with one version and −0.05 with another. One partition is one draw.
> The evaluation was repeated over 50 partitions built independently of
> scikit-learn (`pipelines/repeated_publication_cv.py`; identical partitions and
> results to the second decimal with scikit-learn 1.7.2 and 1.9.1). The numbers
> to quote for an unseen publication are these, as median (5th to 95th
> percentile):
>
> | target | forest R² | forest mean abs. error | median-baseline error | forest beats median | 90% interval |
> |---|---|---|---|---|---|
> | yield, log10 STY | 0.37 (0.31 to 0.44) | 0.37 (0.35 to 0.39) | 0.51 | 100% of partitions | factor 7.3 (half-width 0.86) |
> | CO2 conversion, points | 0.09 (−0.17 to 0.25) | 5.4 (5.0 to 6.1) | 5.7 | 76% | ±11.2 |
> | selectivity, points | 0.03 (−0.13 to 0.15) | 24.0 (22.2 to 26.0) | 26.0 | 94% | ±51.8 |
>
> Linear model, same partitions: R² 0.13 (0.01 to 0.28) for the yield, −0.04 and
> −0.41 for conversion and selectivity. Interval coverage over the partitions:
> 89.3%, 89.6%, 88.4% against a nominal 90%.
>
> What changes:
> - **Yield: better and stable.** R² 0.37, not 0.27; interval a factor of 7.3,
>   not 8.7. The forest clearly beats the linear model (0.37 against 0.13). The
>   statement below that the forest "is no better than the linear model" was an
>   artefact of the single partition and is withdrawn. These partitions hold
>   equal numbers of publications per fold; `GroupKFold` balanced rows.
> - **Conversion: worse. The estimate is withdrawn from the app.** The rule,
>   fixed before the run, was to estimate a quantity only if the forest beats
>   the training median in at least 90% of partitions. Conversion reaches 76%.
>   "Weakly predictable, R² 0.22" was a favourable draw.
> - **Selectivity: unchanged in practice, still withheld.** It passes the 90%
>   rule (94%), with a gain of 2 points of error out of 26 and an interval of
>   ±52 points on a 0–100 scale. Keeping it withheld is a judgement made AFTER
>   seeing the result, not part of the rule, and is recorded here as such.
> - The single-partition files now use the version-independent partition
>   (seed 0): `results/sty_model_evaluation_2026-11-22.json` and
>   `results/conversion_selectivity_evaluation_2026-11-22_v2.json`. The earlier
>   files are kept. The random and by-family rows below are unaffected.
> - Not redone: the descriptor experiment (`docs/OXIDE_DESCRIPTORS.md`) used the
>   same single `GroupKFold` partition for its primary test. Its result was
>   negative; whether it would stay negative over many partitions was not
>   checked.
>
> Record: `results/repeated_publication_cv_2026-11-22/`.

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


---

# Conversion and selectivity (second dataset)

Reproduce: `python -c "from co2dash.conversion_model import evaluate; print(evaluate('conversion'))"`.
Recorded results: `results/conversion_selectivity_evaluation_2026-11-22.json`;
`tests/test_conversion_model.py` recomputes them.

## Data

Toldy, Krejčí, Santasalo-Aarnio, Rinke & Pisal, *TheMeCat*, Sci. Data (2025),
doi:10.1038/s41597-025-06482-8; data Zenodo doi:10.5281/zenodo.17085762 v1.0,
CC BY 4.0. The file has 1124 lines, 303 of them empty: 821 measurements from 52
publications. CO2 conversion is reported for 805 rows and methanol selectivity
for 779. Reported yield equals conversion × selectivity to within 0.01 point
(median), so the three columns are consistent. 12 of the 52 publications are
also in the Suvarna dataset.

## Method

Identical to the yield model: same forest and fixed hyperparameters, same
baselines, same three hold-out schemes, same conformal interval. Fixed before
any held-out score was seen: targets in percentage points, untransformed;
missing numeric features flagged, not imputed; no row dropped for being zero.

## Results, CO2 conversion (median 6.4%, sd 8.5 points)

| held out | model | R² | mean abs. error (points) |
|---|---|---|---|
| random 5-fold | median | -0.06 | 5.6 |
| random 5-fold | linear | 0.71 | 3.3 |
| random 5-fold | forest | 0.87 | 2.0 |
| by publication | median | -0.06 | 5.7 |
| by publication | linear | -0.29 | 7.5 |
| by publication | forest | 0.22 | 4.8 |
| by active component | median | -0.17 | 6.0 |
| by active component | linear | -0.92 | 9.4 |
| by active component | forest | -0.28 | 6.5 |

90% interval: ±9.5 points; coverage on held-out publications 89.3%.

## Results, methanol selectivity (median 65%, sd 30.7 points)

| held out | model | R² | mean abs. error (points) |
|---|---|---|---|
| random 5-fold | median | -0.02 | 25.4 |
| random 5-fold | linear | 0.69 | 12.6 |
| random 5-fold | forest | 0.80 | 8.8 |
| by publication | median | -0.10 | 26.4 |
| by publication | linear | -0.34 | 26.6 |
| by publication | forest | -0.04 | 24.7 |
| by active component | median | -0.37 | 29.2 |
| by active component | linear | -0.68 | 32.5 |
| by active component | forest | -0.18 | 27.2 |

90% interval: ±53 points; coverage 88.2%.

## Reading

- **Selectivity cannot be predicted from these data.** On unseen publications
  the forest is no better than the median (24.7 against 26.4 points, R² −0.04),
  and its interval, ±53 points, covers most of the 0–100 range. The app shows
  the evaluation and offers no selectivity estimate.
- **Conversion is weakly predictable.** On unseen publications R² is 0.22 and
  the mean error 4.8 points, against 5.6 for the median. With a median
  conversion of 6.4%, an error of 4.8 points is most of the value. The app
  offers the estimate with its ±9.5-point interval and does not feed it into
  the verdict.
- **On an unseen active component both fail** (R² below zero): the model
  carries the level of the families it knows into the one it does not.
- The linear model is worse than the median off the random split. With targets
  in raw points it extrapolates badly; this is reported, not fixed.
- The pattern is the one seen for the yield: 0.87 and 0.80 on a random split,
  near zero where it matters.

## What this means for the tool

Neither dataset supports predicting the two catalyst levers of the economics
(conversion and selectivity) for a new catalyst from its recipe. They remain
inputs. The estimate for conversion is a prior, to be replaced by a measurement.
