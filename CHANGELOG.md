# Changelog

## 0.9.6 — 2026-12-02

### Added
- **"The scenario being judged"** at the top of the Decision page: product and
  reaction, the question in one sentence, the inputs grouped as plant,
  catalyst, energy and hydrogen, market and climate, where they come from, and
  a full list of inputs with units and sources.

## 0.9.5 — 2026-12-02

### Added
- **CO₂Dash logo**: in the app header (all pages), at the top of the
  sidebar and of the Guide, and at the top of the README
  (`docs/assets/co2dash_logo.png`; app copy `app/assets/co2dash_logo_app.png`,
  800 px wide).

## 0.9.4 — 2026-12-02

### Added
- **Fourth example scenario, Marginal**: onshore wind and a hypothetical
  electricity price of 0.045 per kWh (48 % chance under 300 $/t). The four
  methanol examples now cover the four verdicts. The existing example files
  were regenerated and list the newer fields at neutral values; their results
  are unchanged.

## 0.9.3 — 2026-12-02

### Added
- **Bundled examples inside the app**, no download needed: example scenarios
  (sidebar, section 1), example descriptor tables and electrolysis
  measurements (section 3), and the synthetic pilot table (toggle on *Pilot
  data*). The run manifest records them as "bundled example".

## 0.9.2 — 2026-12-02

### Fixed
- **ImportError on the hosted app after an update** (`LOOP_SHARE_HIGH` not
  found). The hosting service reran the new app file but kept the previous
  `co2dash` modules in memory. The app now discards a loaded `co2dash` whose
  version or location differs from `src/` before importing it. Regression
  test: `test_a_stale_co2dash_module_is_replaced_by_src`.

## 0.9.1 — 2026-12-02

### Added
- **Guide page** and `docs/USER_GUIDE.md`: what the app answers, a
  five-minute walk-through, every sidebar input, every page, the file formats,
  worked examples, limits, glossary and troubleshooting.

### Changed
- Plainer wording throughout: the verdict metrics read "Chance it removes CO₂",
  "Chance it costs under … $/t CO₂" and "Abatement cost, median" (the
  symbols stay in the tooltips); every sidebar input has a tooltip; outdated
  statements removed (equilibrium is now checked; thermal pilot measurements
  go to *Pilot data*); *Methods and limits* lists the equilibrium limit, the
  catalyst headroom and the new uses.

## 0.9.0 — 2026-12-02

### Changed
- **Licence: Apache License 2.0**, copyright 2026 Marco Fronzi (`LICENSE`,
  `NOTICE`). Replaces the proprietary licence of 0.2.0–0.8.0. Bundled datasets
  keep their CC BY 4.0 licences, listed in `NOTICE`.
- **Investment share of the synthesis loop** now starts at 0.27, the reactor's
  share of the equipment cost of a published plant (Nyári et al., J. CO₂ Util.
  2020, Table A4); up to 0.89 with compressors and heat exchangers.

## 0.8.0 — 2026-12-01

### Changed
- **OC22 only.** The Oxide screening page offers only the OC22 DFT table (or an
  upload). The nine-oxide UMA table moved to its results folder and is no
  longer shipped in the app; example descriptor files are now cut from OC22.
- **Catalyst headroom is the first block of the Decision page**, with a
  one-line answer, the key numbers and a cost chart term by term.

### Added
- **Equilibrium limit** of the per-pass conversion (ideal gas; NIST WebBook
  and Chen et al. 1977 data): used for the ideal catalyst and to flag values
  above it. Reactor temperature input. `docs/EQUILIBRIUM_AND_CAPEX.md`.
- **Investment that depends on the per-pass conversion** through the loop
  share (user input, no default share) and a cost-capacity exponent.
- **Pilot data page**: upload a laboratory's measurements; checks against
  equilibrium; each catalyst run through the scenario. `docs/PILOT_DATA.md`.
- **Methane (Sabatier) and CO (reverse water-gas shift)** as thermal products,
  with equilibrium limits; natural-gas price from EIA (Henry Hub 2025) on the
  CH4 heating value; RWGS heat at least the reaction enthalpy. Their loop and
  catalyst starting values are the methanol plant's and are labelled so.

## 0.7.0 — 2026-12-01

### Added
- **Catalyst headroom** on the Decision page (`co2dash.headroom`,
  `docs/CATALYST_HEADROOM.md`): the scenario next to an ideal-catalyst bound
  and an outer bound without investment. Says whether any catalyst can change
  the decision in the user's economic context and, if not, which inputs can.
  Included in the exported brief and manifest.
- **OC22 DFT descriptor table**: 15,162 values for 9,085 surfaces of 3,032
  oxides (53 cations), extracted from the public OC22 data without any
  calculation (`pipelines/build_oc22_dft_table.py`, `docs/OC22_DFT_TABLE.md`).
  Default table on *Oxide screening*, which gains element and formula filters
  and a one-row-per-surface view. The UMA table for nine oxides stays
  selectable.

## 0.6.1 — 2026-11-22

### Corrected
- **By-publication scores of the literature models.** They came from a single
  partition of the publications, which depended on the scikit-learn version.
  Re-evaluated over 50 version-independent partitions
  (`pipelines/repeated_publication_cv.py`). Yield: R² 0.37 (0.31 to 0.44),
  interval a factor of 7.3 (was 0.27 and 8.7). Conversion: R² 0.09 (−0.17 to
  0.25), beats the median in 76% of partitions; **the conversion estimate is
  withdrawn from the app**. Selectivity stays withheld.
- **Grid carbon intensities** checked against their sources: India 0.708 (was
  0.713, the 2023 value), NSW 0.64 (was 0.66, the 2024–25 factor), Germany's
  source named (UBA; direct CO₂, a different basis from Ember), and the
  dedicated-renewable entry split into solar PV 0.048 and onshore wind 0.011
  (IPCC AR5 Annex III medians).

### Added
- The break-even electricity carbon intensity is shown under the region menu.
- Example scenario files with different outcomes and example descriptor tables
  in `examples/`.

## 0.6.0 — 2026-11-22

The application is structured around metal oxides only.

### Added
- **Conversion and selectivity from a second public dataset** (TheMeCat, 821
  measurements, CC BY 4.0; `co2dash.conversion_model`). Evaluated like the
  yield model. On unseen publications conversion is weakly predictable (R² 0.22,
  ±9.5 points) and selectivity is not (R² −0.04): the app estimates the first
  and withholds the second.

### Removed from the app
- The alloy (high-entropy alloy) discovery page, its DFT-workbook upload and
  the hook that pushed a model-derived cell voltage into the scenario. The page
  is parked in `app/legacy/`; the library code and its tests are unchanged.

### Changed
- *Oxide screening* is available for both processes, with the descriptor upload.
- The electrolysis process keeps its economics and has no catalyst model.
- Methods page and README describe the oxide tool; older documents carry a
  notice.

## 0.5.0 — 2026-11-22

### Added
- **Benchmark of two public models on OC22** (400 adsorbate/slab pairs).
  UMA-S-1.2.1 (task oc22): centred error 0.14–0.23 eV on unseen materials, with
  outliers. MACE-MPA-0: 0.42–0.60 eV. Only UMA passes the gate fixed in advance.
- **Descriptor table for nine oxides**, computed with UMA and shown on the
  *Oxide screening* page with its warnings. The values are unreferenced
  total-energy differences, not adsorption energies.
- **Pre-registered experiment**: adding the descriptors to the yield model does
  not improve it (R² 0.203 → 0.215 on unseen publications; 5 of 9 on unseen
  oxides; both below the thresholds). See `docs/OXIDE_DESCRIPTORS.md`.
- `pipelines/`: scripts for the benchmark, the descriptors and the experiment.

### Changed
- The thermal route's descriptors are named `dE_*` to mark them as
  unreferenced.

## 0.4.0 — 2026-11-21

### Added
- **Literature yield model** (`co2dash.performance`, page *Literature yield
  model*): methanol space-time yield from catalyst description and test
  conditions, trained on 1234 public measurements (Suvarna et al. 2022,
  CC BY 4.0, shipped in `data/public/`). Evaluated three ways. On unseen
  publications R² is 0.27 and the 90% interval is a factor of 8.7; on an unseen
  catalyst family it has no skill. The 0.87 of a random split is reported as
  what it is. See `docs/PERFORMANCE_MODEL.md`.
- External process heat as an input of the thermal model (zero by default).
- `THIRD_PARTY_NOTICES.md`: licences of libraries, data and models, including
  the text of the UMA weights licence, and the open questions.

### Changed
- **Licence: proprietary, all rights reserved.** The 0.1.x public release stays
  MIT.
- Deployment documents are hosting-neutral.
- The literature seed test follows the data as shipped (6 studies).
- New dependency: scikit-learn.

### Not done
- No surface descriptor values: UMA needs the account holder to accept its
  licence on Hugging Face. No relation from surface descriptors to performance.
- No equilibrium check in the thermal model: no cited thermodynamic data for
  methanol were brought into the project. Compression is still not validated.

## 0.3.0 — 2026-11-21

Oxides and thermal hydrogenation.

### Added
- **Thermal CO₂ hydrogenation to methanol** as a second process next to
  electrolysis (`co2dash.thermal.ThermalScenario`). Levers: per-pass conversion,
  selectivity, space-time yield, catalyst lifetime, purge, pressure, hydrogen
  made on site or purchased. Same outputs as before (LCOP, net abatement, MAC),
  so the verdict, Monte-Carlo, targets, comparison and export work on it.
- **Route registry** (`co2dash.reactions`): each route names its reaction, its
  process kind and the surface descriptors it asks for.
- **Check against a published plant** (`co2dash.validation_thermal`,
  `docs/VALIDATION_THERMAL.md`): hydrogen feed, two climate balances and the
  variable cost of the JRC 2016 methanol plant reproduced within 0.3 % from its
  own inputs, with one calibrated parameter (the purge). The loop-yield formula
  alone overestimates the yield by 2.5 points; this is reported.
- **Oxide descriptor contract** (`co2dash.descriptors`) and an *Oxide screening*
  page: a table of surface energies with origin, method, source and a
  training-domain flag. Values predicted on the OC22 task are marked as
  extrapolations when the adsorbate is not in OC22.
- Example scenario `examples/example_SCENARIO_methanol_thermal_JRC2016.yaml`
  and a synthetic descriptor table in `examples/test_kit/`.

### Changed
- The app opens on thermal hydrogenation. Electrolysis and the alloy workbook
  chain are unchanged and one click away (*Process* in the sidebar).
- The cost table in the brief lists whatever terms the route has.

### Not done
- No descriptor values are shipped and no interatomic potential is run. The
  batch script that would fill the table with a public model is not written.
- No relation from descriptors to conversion or selectivity exists.
- The thermal model has no equilibrium check, no heat integration and no
  distillation energy. See *Methods and limits*.

## 0.2.0 — 2026-11-21

From a single-screen dashboard to a decision workspace with auditable exports.

### Corrections that change numbers

- **Conventional product price on the lever scenario.** The levers used
  0.40 $/kg for every product. They now default to the sourced value for the
  selected product (`defaults.CONVENTIONAL_PRICE`: CO 0.60, formate 0.74,
  methanol 0.45 $/kg) and the value is an editable input. Every MAC shown from
  the levers changes. YAML scenarios are unaffected.
- **Sensitivity tab ranges.** The tab still used hand-written ranges, the
  practice the README already described as fixed (it was fixed only in
  `recommend`). It now uses the central 90% of the distributions the
  Monte-Carlo samples, reports the reliability diagnostics, and offers the
  bounded "viable or not" target. Rankings on that tab can differ from 0.1.0.
- **One Monte-Carlo behind verdict and recommendation.** The headline and the
  recommendation panel used slightly different generic spreads (e.g. FE ±0.10
  vs ±0.05). `recommend(..., distributions=...)` now receives the ones that
  produced the verdict.
- **One verdict definition** (`decision.classify`). `recommend` had three
  states, the app four; both now use the four-state rule.

### Added

- `decision.py`: `assess()` → `Assessment` (nominal KPIs, MC verdict, cost
  terms, closed-form break-evens, single-lever targets, plant-scale totals).
- `portfolio.py`: `compare()` and `region_sweep()`.
- `report.py`: run manifest, Markdown decision brief, reloadable scenario
  YAML, zip bundle with checksums.
- `config.load_scenario_text` and `ScenarioError`: malformed, incomplete or
  mistyped scenario files are rejected with a message naming the field.
- Multipage app (`app/app_pages/`), plant and market assumptions exposed as
  inputs, carbon price in $/t, per-page caveats, headless app tests.

- Optional sign-in gate (`app/auth.py`): OpenID Connect via `st.login` plus an
  e-mail allow-list, configured in secrets. Open when unconfigured; fails
  closed when configured without a list; `CO2DASH_REQUIRE_AUTH=1` refuses to
  serve an instance that would otherwise come up open.

### Fixed

- A stale DFT workbook could stay cached in the session after uploading a
  different file.
- Absolute reference mode accepted the placeholder zeros as gas-phase energies.
- A broken scenario file raised a stack trace.
- MAC histogram labels overlapped; the feasibility boundary was not white.
- Upload cap lowered from 200 MB to 20 MB; container runs as a non-root user.

### Not done / not verified

- No user accounts, persistence or multi-tenancy (sign-in gate: see below).
- Third-party data licences not reviewed.
- Not load-tested; accessibility not audited against WCAG 2.2 AA.
- `tests/test_calibration_harness.py::test_literature_seed_dataset_wellformed`
  fails against the working tree: it expects 7 rows in the literature CSV and
  the uncommitted edit leaves 6.
