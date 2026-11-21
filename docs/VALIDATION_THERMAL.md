# Thermal hydrogenation engine: check against a published plant

Reproduce: `python examples/validate_thermal_jrc2016.py` (also shown live on the
app's *Methods and limits* page, and asserted in `tests/test_thermal.py`).

## Reference

M. Pérez-Fortes and E. Tzimas, *Techno-economic and environmental evaluation of
CO2 utilisation for fuel production. Synthesis of methanol and formic acid*, JRC
Science for Policy Report EUR 27629 EN, 2016
(<https://publications.jrc.ec.europa.eu/repository/handle/JRC99380>). Values are
from its Table 2, Table 3, Table 12 and section 3.4, read from the PDF on
2026-11-21. Prices are EUR 2014 and are not converted.

The reference is a CHEMCAD process simulation of a 440 kt/yr plant, not a
measured plant. Agreement shows that the accounting is the same. It does not
show that either describes a real plant.

## Result

| kind | quantity | unit | published | model | difference |
|---|---|---|---|---|---|
| prediction | overall carbon yield of the loop | fraction | 0.94 | 0.9637 | +2.53% |
| validation | H2 fed | t/t MeOH | 0.2006 | 0.2006 | +0.02% |
| validation | net CO2, grid-powered electrolyser | t CO2/t MeOH | -4.70 | -4.700 | <0.01% |
| validation | CO2 used, renewable electrolyser | t CO2/t MeOH | 1.280 | 1.284 | +0.29% |
| consistency | electricity, total | MWh/t MeOH | 11.954 | 11.956 | +0.02% |
| validation | variable cost of production | EUR/t MeOH | 1120.45 | 1120.6 | +0.01% |
| consistency | fixed cost of production | EUR/t MeOH | 70.44 | 70.33 | -0.16% |
| comparison | ideal feed compression vs published NET electricity | MWh/t MeOH | 0.177 | 0.172 | -2.7% |

## What each kind of row means

- **prediction.** Nothing fitted. The loop-yield formula `Y = x/(x + ξ(1-x))`
  with the published per-pass conversion to methanol (21 %) and recycle purge
  (1 %) gives 96.4 %; the plant reports 94 %. The model has one purge. The plant
  also purges a second flash and loses gas in the crude product. The model is
  therefore an upper bound, by 2.5 points here.
- **validation.** Computed by the engine from the published inputs, after ONE
  parameter is set: an effective purge (1.67 %) chosen so that the overall yield
  equals the published 94 %. That is a calibration of one number. The rows
  marked validation are not used to set it.
  - *H2 fed* is compared with the hydrogen implied by the O2 leaving the
    electrolyser (2 H2 per O2). It tests the assumption that hydrogen and carbon
    have the same overall yield. They do: 94.10 % and 94.08 %.
  - *Net CO2* is the climate balance with the report's grid factor
    (0.508 t CO2/MWh), with and without the electrolyser's electricity.
  - *Variable cost* is CO2, electricity, water, cooling water and catalyst, minus
    the O2 credit, at the report's Table 12 prices.
- **consistency.** Equal by construction. Total electricity is reproduced
  because the electrolysis term (58.7 kWh/kg H2) is derived from it. Fixed cost
  is a division; the small gap comes from deriving the capacity from the rounded
  CAPEX.
- **comparison.** Two different quantities side by side. The ideal isothermal
  work to compress the fresh feeds is close to the plant's net non-electrolyser
  electricity, but the plant drives its CO2 compressors with steam from reaction
  heat and recovers power from the purge. The closeness is not evidence for the
  compression model.

## What is not checked

- The compression sub-model against a real compressor train. No published
  figure for gross compression power, loop pressure drop or efficiency was used.
- Capital cost. CAPEX is an input.
- Process heat. External heat is an input, zero in this check: the reference
  plant covers its own heating need (0.439 MWh/t MeOH) with reaction heat.
- Any second reference. One simulated plant is not a validation set.
- Any link from surface descriptors to conversion, selectivity or space-time
  yield. None is built.
- Equilibrium: nothing stops a conversion above the thermodynamic limit.

## What would falsify it

A plant or simulation with a published mass balance in which hydrogen and
carbon overall yields differ by more than a few percent, or in which the purge
is not the dominant loss, would break the two assumptions the loop rests on.
