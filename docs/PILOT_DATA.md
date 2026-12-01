# Pilot laboratory data

Page *Pilot data* (methanol route); module `co2dash.pilot`; template from the
page; synthetic test file `examples/test_kit/SYNTHETIC_pilot_measurements.csv`.

A laboratory uploads its own measurements. Each row is checked (ranges,
missing values, percent units) and compared with the equilibrium limit at its
own temperature, pressure and feed; rows above the limit are flagged, not
dropped. Per catalyst, the condition with the most rows is summarised (mean,
sample standard deviation for n ≥ 2); other conditions are listed, not
averaged in; no row is chosen for being the best.

Each catalyst's measured conversion, selectivity and space-time yield replace
the levers of the sidebar scenario; the page gives its verdict, abatement cost,
share of the equilibrium limit reached, and the OC22 descriptors available for
its formula (exact formula match).

Limits: a laboratory per-pass conversion depends on space velocity and does
not carry over to a plant loop; the verdict uses the generic what-if spreads,
not the measurement uncertainty; deactivation is shown, not turned into a
catalyst lifetime. No real pilot data are in the repository.
