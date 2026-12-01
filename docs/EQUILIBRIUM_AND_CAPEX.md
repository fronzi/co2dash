# Equilibrium limit and catalyst-dependent investment

## Equilibrium limit (`co2dash.equilibrium`)

Per-pass conversion of carbon to product cannot exceed chemical equilibrium at
the reactor temperature and loop pressure. The tool computes that limit and
uses it (i) as the per-pass conversion of the ideal catalyst in the catalyst
headroom, (ii) to flag scenarios and pilot measurements that claim more.

Data (gas phase, 1 bar standard state):

- CO2, H2, CO, H2O, CH4: Shomate coefficients, NIST Chemistry WebBook (SRD 69),
  read 2026-12-01. The H2O gas fit starts at 500 K; below it the fit is
  extrapolated and the result is flagged.
- CH3OH: Chen, Wilhoit & Zwolinski, J. Phys. Chem. Ref. Data 6, 105 (1977),
  doi:10.1063/1.555545, Table 4 and ΔfH°(298.15 K) = −48.06 kcal/mol; entropy
  moved from 1 atm to 1 bar; cubic-spline interpolation between tabulated
  temperatures.

Method: G = ΔfH°(298) + [H(T) − H(298)] − T S(T); K = exp(−ΔrG/RT); ideal gas;
one pass; fresh feed of CO2 and H2 at the stoichiometric ratio. Reactions:
methanol (with and without the reverse water-gas shift), methane (Sabatier),
CO (reverse water-gas shift).

Checks (`tests/test_equilibrium.py`): the tabulated methanol point is
reproduced; ΔrH(298) follows from the sourced formation enthalpies
(methanol −49.4 kJ/mol, RWGS +41.2 kJ/mol); van 't Hoff consistency (RWGS and
methane exact, methanol within 0.5 % because H and S are splined separately);
the directions Le Chatelier requires; the JRC plant's 21 % per pass is below
the limit over 480–540 K at 78 bar.

Limits: no fugacity corrections (ideal gas at 50–100 bar); a real recycle loop
feeds CO and inerts back, which changes the equilibrium; **not compared with a
published equilibrium table**. Reactor temperature is a user input: the
starting values (523 K methanol, 573 K methane, 1073 K CO) are assumptions.

## Investment that depends on the catalyst (`thermal.capex_effective`)

    CAPEX(x) = CAPEX_ref · [(1 − f) + f · (x_ref / x)^n]

- x: carbon to product per pass; x_ref: the per-pass value the investment
  figure was costed for (starting value 0.21, the JRC plant).
- f: share of the investment in the synthesis loop (reactor, recycle
  compressor, loop heat exchangers); 0 means the investment does not depend on
  the catalyst. Starting value in the app: **0.27**, the reactor's share of the
  purchased-equipment cost of a 5 kt/day CO2-to-methanol plant (Nyári et al.,
  J. CO2 Util. 39 (2020) 101166, doi:10.1016/j.jcou.2020.101166, Table A4:
  reactor 16.43 of 60.49 M€ 2018). Reactor, compressors, heat-exchanger network
  and flash separators together give 0.89, an upper value (part of the
  compression is CO2 feed compression). Both are shares of the synthesis plant
  without electrolyser and capture, and equal shares of the investment only if
  installation factors are uniform. If the investment you enter includes the
  electrolyser, scale f down.
- n: cost-capacity exponent, 0.6 by the 'six-tenths' rule usually attributed
  to R. Williams Jr., Chemical Engineering, December 1947 (volume and page not
  verified here); published exponents span about 0.3–0.85.

Reason: the gas flow through the reactor per unit of product is proportional
to 1/x, so a catalyst with a higher per-pass conversion needs a smaller loop.
Inerts, purge composition and minimum equipment sizes are ignored. The
equipment-cost breakdown of the JRC plant could not be re-read (the report was
not reachable on 2026-12-01); the share comes from Nyári et al. instead, whose
plant is not the JRC plant.
