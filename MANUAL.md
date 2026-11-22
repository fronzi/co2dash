# co2dash — User Manual

> **Superseded in part.** This document was written for version 0.2, when the
> tool was built around high-entropy-alloy electrocatalysts. Since 0.5 the
> application is structured around metal oxides, and the alloy workflow it
> describes is no longer in the app (the code is kept as legacy). For the
> current tool see `README.md`.


A rigorous guide to using the co2dash dashboard: what each control does, how to
read every output, what the tool is genuinely useful for, and — with equal care —
what it cannot tell you. Read §1 and §9 before drawing conclusions from it.

---

## 1. What this is, and what it is not

co2dash is a **decision-support and prioritisation** tool for electrochemical
CO₂-utilisation routes. Given the properties of a catalyst/process and its
economic context, it estimates three things a chemist cannot read off directly:

- **cost** — the levelized product cost (LCOP) and the marginal abatement cost
  (MAC, $/tonne CO₂);
- **climate benefit** — net CO₂ abatement after subtracting the emissions of the
  energy used;
- **risk** — not a single number but a *probability distribution*, because the
  inputs are uncertain.

It is **not**: a detailed process-engineering TEA (it uses a levelized-cost model,
not a full cash-flow with tax/depreciation); a guarantee of an exact cost; or a
predictor you should act on without reading its uncertainty. Its purpose is to
tell you **which route/parameter/catalyst to pursue next**, with honest error
bars — not to certify a final price.

---

## 2. Opening the app

Open the URL (or run `streamlit run app/streamlit_app.py` locally).

- **Sidebar — inputs**, in three steps: (1) the scenario, (2) the carbon price
  it is judged against, (3) your own data files, optional.
- **Top bar — six pages.** A status line under it repeats the verdict and the
  scenario on every page.

Everything recomputes when an input changes (40,000 Monte-Carlo draws, seed 0).

---

## 3. The inputs (sidebar)

### 3.1 Scenario

Either **levers** (what-if exploration) or a **scenario file** (defensible
analysis). A loaded file hides the levers.

| Lever | Units | Engine variable | Note |
|---|---|---|---|
| Product | — | stoichiometry | CO, formate (2 e⁻) or methanol (6 e⁻) |
| Faradaic efficiency | fraction | `faradaic_efficiency` | energy scales as 1/FE |
| Cell voltage | V | `cell_voltage` | energy scales linearly |
| Electricity price | $/kWh | `c_elec` | |
| Total plant CAPEX | M$ | `capex_total` | an estimate unless costed |
| End-of-life release φ | fraction | `release_fraction` | 0 durable, 1 fuel |
| Region / grid intensity | kg CO₂/kWh | `grid_intensity` | static sourced 2024 averages, or custom |

*Market and plant assumptions* (expander): conventional product price (default
per product, with its source), annual production, fixed O&M, CO₂ feed cost,
discount rate, lifetime, capture and process emissions.

A **scenario file** is YAML in which each value may carry
`{value, std, tier, source}`. The tier sets a floor on the uncertainty. The
file must be complete; an unknown, missing or mistyped field is rejected with a
message, and the levers are used instead — visibly.

### 3.2 Decision threshold

**Carbon price ($/t CO₂)** — the value of a tonne avoided that the route is
judged against. It is your input; the tool assumes no market value.

### 3.3 Your data

A measurements CSV (Compare page) and a DFT workbook (Catalyst discovery page).
Files are processed in memory and not stored.

---

## 4. Decision page

**Verdict**, assigned from two Monte-Carlo probabilities:

| verdict | rule |
|---|---|
| Not climate-positive | P(net > 0) < 50% |
| Feasible | otherwise, P(MAC < price) ≥ 50% |
| Marginal | otherwise, P(MAC < price) ≥ 15% |
| Not feasible at this price | otherwise |

The MAC median and range are taken over the draws with positive net abatement
only; the excluded share is printed next to them.

**At the central inputs** — levelised cost, electricity use, net abatement,
abatement cost, break-even grid intensity.

**Research targets** — the value each lever must reach, moved alone, for net
removal with MAC below the carbon price. A central-estimate crossing (about a
50% chance), on a 60-point sweep.

**Economic thresholds** — carbon price for break-even (= MAC), electricity
price for that carbon price and for cost parity, cost premium over the
conventional product. Closed-form; see `docs/METHODS.md`.

**At plant scale** — net CO₂ abated, CO₂ fed, electricity (GWh/yr; annual mean
MW, not nameplate), cost premium per year.

**Recommended next steps** — adds a Sobol analysis and separates what to
engineer from what to measure. It uses the same distributions as the verdict.

---

## 5. The other pages

### 5.1 Cost and climate
- **Cost and uncertainty** — cost build-up and the MAC histogram ($/t).
- **Viability map** — two levers swept on fixed display ranges; white line =
  MAC equals the carbon price; blank = no net abatement.
- **What drives the answer** — Sobol indices over the central 90% of the same
  distributions the Monte-Carlo uses. If the first-order indices explain less
  than half the variance the page says so; use "Viable or not" then.
- **Inputs and sources** — the provenance table of a loaded scenario.

### 5.2 Compare options
- **Saved scenarios** — save the current sidebar state under a name, change
  it, save again; ranked table, CSV export. Session-only.
- **Grid regions** — the current scenario on each sourced grid profile. Only
  the carbon intensity changes, not the electricity price.
- **Measured catalysts** — your CSV, one row per catalyst. Unit slips are
  fixed and reported; impossible values exclude the row; unmeasured inputs come
  from the loaded scenario file or from sourced defaults, labelled.

### 5.3 Catalyst discovery
Needs a DFT workbook. **Predict from composition** derives a cell voltage only
with an anchored or absolute energy reference, and pushes it to the decision
with its origin recorded. An anchor without a citation marks every absolute
number as not quotable. **Next calculation** and **Model reliability** work on
one intermediate at a time.

### 5.4 Report and export
One .zip: `decision_brief.md`, `manifest.json` (inputs with tier and source,
distributions, seed, versions, code revision, limits), `scenario.yaml`
(reloadable), `mc_percentiles.csv`, comparison tables, `SHA256SUMS.txt`.

### 5.5 Methods and limits
Equations, verdict convention, evidence status, built-in data with sources.

---

## 6. Which input drives the spread

It is computed per scenario, not assumed. In some scenarios it is CAPEX; in
others FE or the grid. Check the sensitivity tab before deciding what to
measure.

---

## 7. How to interpret the uncertainty (the core idea)

Every probability comes from a **Monte-Carlo** propagation: the inputs are sampled
from distributions (set by the YAML data tiers, or a generic spread on sliders) and
pushed through the TEA/LCA/MAC engine ~40,000 times. So:

- **P(net>0) = 0.91** means: across the plausible range of inputs, the route
  removes CO₂ in 91% of cases.
- A **wide MAC distribution** is information, not a defect — it says the answer is
  genuinely uncertain given what's known (because some inputs are estimates).
- **Calibration** (§5.5) is what makes these probabilities honest for a *learned*
  surrogate: an over-confident model would make P(...) look more certain than it is.

The guiding principle: the tool is designed to **widen its uncertainty and say so**
when data is poor, rather than produce a confident single number.

---

## 8. What the tool is good for (utility)

- **Screening routes** — comparing CO vs formate vs methanol on cost/climate/risk.
- **Finding the binding constraint** — is viability limited by the catalyst
  (FE/voltage), the energy (grid/price), or the plant (CAPEX)?
- **Setting research targets** — the feasibility envelope gives the numeric value a
  property must reach.
- **Prioritising computation/experiments** — active learning ranks the next
  catalyst to study.
- **Geographic/energy scenarios** — the grid-region selector shows where a route is
  climate-positive (e.g. renewable-powered vs a fossil grid).
- **Honest communication** — every output carries an uncertainty and, for YAML
  scenarios, a source.

---

## 9. Limits and cautions (read this)

1. **Decision-support, not exact costing.** Outputs are for prioritisation and
   comparison. Do not quote a single MAC as a project cost.
2. **Model scope (CRF, not NPV).** LCOP uses a capital-recovery factor, not a full
   cash-flow with tax/depreciation. It matches published *cost-of-production*
   figures, not end-of-life NPV. (Validated against Jouny 2018 and Osorio-Tejada
   2024 — see `VALIDATION.md`.)
3. **CAPEX is an estimated input, not predicted.** Whether it dominates the MAC
   spread depends on the scenario and is computed, not assumed.
4. **Descriptor→activity is solid; descriptor→FE is aspirational.** Predicting
   *activity* from DFT descriptors rests on established physics; predicting
   *faradaic efficiency* (selectivity) from descriptors is much harder and is not a
   finished capability here.
5. **The discovery↔decision join is partial.** Real catalysts and public DFT
   surfaces live in different material spaces; only ~30% of a typical experimental
   corpus maps to public descriptors, the rest needs bespoke DFT. The tool
   quantifies this gap rather than hiding it.
6. **Low-quality data → wider uncertainty + warnings, never fabrication.** If you
   feed sparse or noisy data, the tool flags the quality tier and refuses to
   over-claim; small datasets give coarse, explicitly-caveated results.
7. **Validation status is mixed by branch.** Physics reproduction is machine-
   precision; the calibration machinery is proven on real data; but some model
   branches (e.g. descriptor→FE on real CO₂RR data) are still small/illustrative.
   Check `VALIDATION.md` for what is solid vs demonstrative.
8. **Live web connectors run separately.** Grid/price/descriptor fetches are one-off
   steps on a networked machine; the app itself reads cached values.
9. **Demo-data / privacy.** On the public Streamlit demo, use only public or
   synthetic inputs; do not upload confidential or partner data (see
   `STREAMLIT_DEPLOY.md`).

---

## 10. Validation summary

The engine reproduces Jouny et al. 2018 (physics, machine precision) and
Osorio-Tejada et al. 2024 (levelized cost, 1–4%); the calibration gate recovers
honest coverage on synthetic ground truth, real public DFT, and real experimental
FE. Full details, tables, and honest limitations are in **`docs/VALIDATION.md`**.

---

## 11. Reproducibility & provenance

- YAML scenarios carry a **data tier and source** per field — the audit trail for
  every number.
- The examples (`examples/…`) reproduce each validation and pipeline step from the
  command line.
- For a defensible analysis, load a YAML scenario rather than sliders, and record
  which scenario file + app version produced a figure.

---

## 12. Glossary

- **LCOP** — levelized cost of product ($/kg).
- **MAC** — marginal abatement cost ($/tonne CO₂ avoided).
- **FE (faradaic efficiency)** — fraction of current producing the target product.
- **Net abatement** — CO₂ stored minus CO₂ emitted by the energy used, per kg.
- **Breakeven grid intensity** — grid carbon above which the route stops abating.
- **Data tier** — provenance/quality label (computed / lab-validated / literature /
  estimated) that sets a value's Monte-Carlo noise floor.
- **Calibration (temperature scaling / conformal)** — making a model's stated
  uncertainty match reality.
- **Sobol ST** — total-effect sensitivity index; how much an input drives the output.

---

## 13. References

- Jouny, Luc & Jiao, *A General Techno-Economic Analysis of CO₂ Electrolysis
  Systems*, Ind. Eng. Chem. Res. 2018.
- Osorio-Tejada et al., *Techno-economic analysis of CO₂ conversion*, Energy
  Environ. Sci. 2024.
- Grid intensities: Ember / IEA 2024; NGA Factors 2025 (Australia).
- See `docs/VALIDATION.md` for the full dataset and method citations.
