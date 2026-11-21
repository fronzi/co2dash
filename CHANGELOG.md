# Changelog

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
