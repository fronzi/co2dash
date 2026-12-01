# Catalyst headroom: is catalyst work worth it in this context?

Module `co2dash.headroom`; panel on the *Decision* page; section in the
exported brief and `catalyst_headroom` in the run manifest.

## Question

Before spending on catalyst experiments or calculations: if the catalyst were
as good as a catalyst can be, would the decision change, with the energy,
hydrogen and carbon prices and intensities of this scenario?

## Method

Three cases, same Monte-Carlo draws and the same input distributions except
those the bound fixes:

| case | what changes |
|---|---|
| scenario | nothing |
| ideal catalyst | per-pass CO₂ conversion 1, selectivity 1, no catalyst cost |
| ideal catalyst, no capital cost | as above, investment 0 |

Outcomes:

- **not decisive**: even the outer bound leaves the verdict unchanged. No oxide,
  dopant or synthesis route can change the decision; the panel lists the
  inputs that can (grid intensity, electricity price, other levers).
- **only with capital**: the ideal catalyst alone does not change the verdict;
  removing the whole investment would.
- **could decide**: the ideal catalyst improves the verdict. The panel then
  gives the value each catalyst property must reach, one at a time.

## Limits

- The ideal catalyst is a bound, not a catalyst. Chemical equilibrium caps the
  per-pass conversion at plant conditions and is not computed here. A "could
  decide" outcome says the catalyst is worth examining, not that a real one
  will get there.
- The investment does not depend on the catalyst in this model. A better
  catalyst would shrink reactor and recycle; the outer bound (no investment at
  all) covers any such saving, so "not decisive" stays robust.
- Thermal route only. For electrolysis the catalyst also sets the cell voltage,
  whose lower bound needs a thermodynamic reference not yet in the tool.
- No empirical value is introduced: only 1, 1 and 0 above.

## Example outcomes (example scenarios, carbon price 300 per t)

Computed with `examples/example_SCENARIO_thermal_*.yaml`; `tests/test_headroom.py`
checks them.

| scenario | outcome |
|---|---|
| A, EU grid | not decisive (not climate-positive with any catalyst) |
| B, onshore wind, published electricity price | only with capital |
| C, onshore wind, hypothetical cheap electricity | not decisive (already feasible) |
| C with a poor catalyst (conversion 0.03, selectivity 0.4) | could decide |
