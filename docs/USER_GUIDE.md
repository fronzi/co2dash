# co2dash user guide

co2dash helps you decide whether a CO₂-to-product route is worth pursuing, and
whether work on the catalyst can change that decision. You describe the
plant and its economic setting; the app tells you if the route removes CO₂,
at what cost per tonne, how sure that answer is, and what would change it.

It is a decision-support tool for research priorities. It is not a plant
cost estimate and does not predict how a new catalyst will perform.

---

## 1. The three questions it answers

1. **Does the route remove CO₂ at all?** A plant that uses fossil electricity
   can emit more CO₂ than it stores. This is checked first.
2. **At what cost per tonne of CO₂ avoided, compared with your carbon price?**
   The extra cost over the conventional product, divided by the CO₂ avoided.
3. **Can a better catalyst change the answer?** Or do energy and prices decide
   whatever the catalyst?

---

## 2. Five minutes to a first answer

1. **Choose the process and product** at the top of the sidebar.
   *Thermal hydrogenation* (CO₂ + H₂ over an oxide catalyst) is the main
   process; it makes methanol, methane or CO. *Electrolysis* has the
   economics only.
2. **Set the catalyst performance**: per-pass conversion, selectivity and
   space-time yield. The starting values are those of a published methanol
   plant (JRC, 2016).
3. **Set the energy**: hydrogen made on site or purchased, electricity price,
   and electricity carbon intensity (pick a region or type a value).
4. **Set your carbon price** (section 2 of the sidebar). It is the value of a
   tonne of CO₂ avoided you want to judge against: a tax, an allowance price,
   a subsidy or an internal price.
5. **Read the Decision page**, top to bottom: the verdict, then *Can a better
   catalyst change this decision?*

Every number you change updates all pages at once.

---

## 3. The sidebar

### Section 1 · Scenario

| Input | What it means | Where the starting value comes from |
|---|---|---|
| Scenario file (.yaml) | A complete scenario saved earlier, with a source and an uncertainty for each value. Replaces the sliders. | Export one from *Report and export*. |
| …or load an example scenario | The example scenarios bundled with the app (section 6). No download needed. Set it back to *None* to return to the sliders. | `examples/` |
| Process | Thermal hydrogenation or electrolysis. | — |
| Product | Methanol, methane (Sabatier) or CO (reverse water-gas shift). | — |
| CO₂ conversion per pass | Share of the CO₂ entering the reactor that reacts in one pass. | JRC methanol plant, 22 %. |
| Selectivity | Share of the converted CO₂ that becomes the product. | 95 %. |
| Space-time yield | kg of product per kg of catalyst per hour. Sets how much catalyst the plant holds. | JRC plant. |
| Hydrogen supply | *On site*: the electrolyser's electricity is counted at your price and carbon intensity. *Purchased*: you give a hydrogen price and its carbon intensity. | — |
| Electricity price | What the plant pays per kWh. Usually the largest cost. | 0.06 $/kWh, a generic value. |
| Total plant CAPEX | Investment for the whole plant. | 50 M$, an order-of-magnitude value. |
| End-of-life release φ | Share of the product's carbon released again later. Use 1 for a fuel that is burned. | 0.10. |
| Electricity carbon intensity: region | Fills the grid intensity from a cited annual average (2024). Only the intensity changes, not the price. | Ember, Australian NGA factors, German UBA, IPCC (see *Methods and limits*). |

**Loop and catalyst assumptions** (expander): purge, loop pressure, **reactor
temperature** (sets the equilibrium limit; starting values are assumptions),
delivery pressures, compressor data, catalyst price and lifetime, external
heat, and the **investment that depends on the catalyst** (see section 5.2).

**Market and plant assumptions** (expander): conventional product price,
annual production, fixed O&M, CO₂ feed cost, discount rate, lifetime, capture
and other process emissions. Each has its source in the tooltip (the ⓘ icon).

Under the region menu the app shows the **break-even electricity carbon
intensity**: above it, the route emits more CO₂ than it stores.

### Section 2 · Decision threshold

Your carbon price, in $ per tonne of CO₂.

### Section 3 · Your data, optional

- **Oxide surface descriptors (.csv)**: your own table; replaces the OC22 table
  on *Oxide screening*. Or pick a bundled example under *…or load an example
  descriptor table*.
- **Measured catalysts (.csv)**, electrolysis only: used on *Compare options*.
  A bundled example is available too.

Files are read in memory for your session and are not stored.

---

## 4. The pages

### 4.1 Decision

**The scenario being judged** comes first: the product and reaction, the
question in one sentence, and the inputs that answer it in four groups (the
plant, the catalyst, energy and hydrogen, market and climate), with where they
come from. *Every input* opens the full list with units and sources.

**The verdict** — one of four words:

| Verdict | Meaning |
|---|---|
| Feasible | Removes CO₂ and, more likely than not, costs less than your carbon price. |
| Marginal | Removes CO₂; 15–50 % of plausible cases cost less than your carbon price. |
| Not feasible at this price | Removes CO₂, but under 15 % of plausible cases cost less than your carbon price. |
| Not climate-positive | More likely than not to emit more CO₂ than it stores. Cost is not the question yet. |

Next to it, three numbers:

- **Chance it removes CO₂** — read this first.
- **Chance it costs under your carbon price.**
- **Abatement cost, median** — the extra cost per tonne of CO₂ avoided.

The chances come from 40,000 random variations of the uncertain inputs. With
the sliders, these variations are generic bands, not your measured
uncertainty; a scenario file with declared uncertainties replaces them.

**Can a better catalyst change this decision?** The most useful block for a
catalyst researcher. The app re-runs your scenario with a *perfect* catalyst:
selectivity 1, no catalyst cost, and the highest per-pass conversion chemical
equilibrium allows at your reactor temperature and pressure. A third case
also removes the whole investment. Three possible answers:

| Answer | What it means for your research |
|---|---|
| **No: energy and prices decide** | Even a perfect catalyst leaves the verdict unchanged. Improving the catalyst will not make this route worth pursuing in this setting. The block lists what would (for example a lower electricity price). |
| **Not on its own** | A perfect catalyst is not enough; only a much cheaper plant would change the verdict. |
| **Yes: the catalyst could decide** | A better catalyst can change the verdict. The block lists how far each catalyst property must go. This is a bound: check that a real catalyst can get there. |

The chart shows the cost of one kg of product term by term, for your scenario
and the two bounds, against the conventional price. It shows at a glance how
small the part a catalyst can touch usually is.

If your per-pass conversion × selectivity is **above the equilibrium limit**,
a red message says so: no catalyst can do that in one pass under those
conditions.

Further down: the key numbers at your central inputs, **research targets**
(the value each input must reach on its own), economic thresholds, totals at
plant scale, and **Recommended next steps** (press *Analyse* for a sensitivity
analysis that separates what to engineer from what to measure).

### 4.2 Cost and climate

- **Cost build-up** of one kg of product.
- **Distribution of the abatement cost** over the random variations.
- **Where is the route viable?** Choose two inputs; the map shows where the
  abatement cost is below your carbon price.
- **Which uncertain input moves the answer most?** A sensitivity ranking.

### 4.3 Compare options

- **Saved scenarios**: set up a scenario, save it, change the sidebar, save
  again; the table ranks them under the same carbon price.
- **Grid regions**: your scenario on every region's electricity carbon
  intensity — where would it remove CO₂?
- **Measured catalysts** (electrolysis): from the uploaded table.

### 4.4 Oxide screening

DFT surface descriptors of **3,032 oxides** (9,085 surfaces) from the public
OC22 dataset. No calculation runs in the app.

- Filter by elements ("Oxides containing") and formula.
- *By surface*: one row per surface, one column per descriptor.
- *Rank by your target windows*: give the range you believe a good catalyst
  has; surfaces are ordered by distance from it. This is your hypothesis, not
  a model.

Read before using: the values are energy differences without a gas-phase
reference, so compare them down one descriptor only. Most come from a single
adsorption site. They have **not** been shown to predict catalyst performance.

### 4.5 Pilot data (methanol)

For a laboratory with its own measurements. Upload a CSV (download the
template from the page). Required columns:

| Column | Unit |
|---|---|
| catalyst_id | text |
| temperature_k | K |
| pressure_bar | bar |
| h2_co2 | molar ratio in the feed |
| co2_conversion | fraction (percent is accepted and converted) |
| selectivity | fraction (to methanol) |

Optional: formula (links to OC22), dopant, ghsv_nl_h_gcat, sty_kg_kg_h,
time_on_stream_h, replicate, source.

The page:
- rejects rows with missing or impossible values and says why;
- flags measurements **above the equilibrium limit**;
- summarises each catalyst at its most-measured condition (mean ± standard
  deviation), without picking the best row;
- runs each catalyst through your scenario: verdict, abatement cost, share of
  the equilibrium limit reached, OC22 descriptors for its formula.

A laboratory conversion depends on space velocity; it does not carry over to
a plant loop as it is.

Try it with the toggle *Use the bundled synthetic example* on the page
(invented rows, labelled as such).

### 4.6 Literature models (methanol)

A model trained on 1,234 published methanol measurements gives a rough
space-time yield for a catalyst of a known family. For a catalyst from a
publication the model has not seen, the 90 % interval is a factor of about 7
either way; for a new catalyst family it has no skill. Conversion and
selectivity are **not** estimated: on unseen publications they cannot be
predicted from the public data. The page shows the full evaluation.

### 4.7 Report and export

Downloads: a decision brief (Markdown), a machine-readable run manifest
(JSON), the scenario (YAML, loads back into the app), and a ZIP bundle with
all of them, the comparison tables and checksums. The catalyst-headroom
result is included in the brief and the manifest.

### 4.8 Methods and limits

The equations, the validation against the published JRC plant, the evidence
behind each part, the built-in data with their sources, and a glossary.
Read it before quoting a number.

---

## 5. Two things worth understanding

### 5.1 Why the catalyst often does not matter

For CO₂ hydrogenation most of the cost and most of the emissions come from
hydrogen and electricity, which stoichiometry fixes. A better catalyst saves
recycle compression, catalyst replacement and a few percent of feed. Unless
energy is cheap and clean, that is rarely enough to change the verdict. The
catalyst-headroom block makes this visible for your own numbers.

### 5.2 Investment that depends on the catalyst

A catalyst with a higher per-pass conversion needs a smaller reactor and
recycle loop. Under *Loop and catalyst assumptions* you set the share of the
investment that sits in the synthesis loop; that part scales with the gas
flow through the reactor (exponent 0.6). The starting share, 0.27, is the
reactor's share of the equipment cost of a published plant (Nyári et al.,
2020); with compressors and heat exchangers it can reach 0.89. If your CAPEX
includes the electrolyser, lower the share.

---

## 6. Worked examples

Pick them in the sidebar under *…or load an example scenario* (no download
needed). All four are the published JRC methanol plant; only the electricity
changes, and together they cover the four verdicts. The prices in C and D
are hypothetical, chosen to show a case; they are not quoted prices. Carbon
price 300 $/t.

| File | Electricity | Verdict | Abatement cost (median) | Catalyst headroom |
|---|---|---|---|---|
| `example_SCENARIO_thermal_A_EU-grid.yaml` | EU grid, 0.213 kg CO₂/kWh | Not climate-positive (9 % chance of removing CO₂) | — | No: energy decides |
| `example_SCENARIO_thermal_B_wind_published-price.yaml` | Onshore wind, published price | Not feasible at this price | 801 $/t | Not on its own |
| `example_SCENARIO_thermal_D_wind_HYPOTHETICAL-mid-price-power.yaml` | Wind and a hypothetical price of 0.045 $/kWh | Marginal (48 % chance under 300 $/t) | 313 $/t | see the app |
| `example_SCENARIO_thermal_C_wind_HYPOTHETICAL-cheap-power.yaml` | Wind and a hypothetical price of 0.03 $/kWh | Feasible | 169 $/t | Already feasible |

Prices in these files are EUR 2014 as published; read "$" as EUR 2014.

Descriptor examples (`examples/example_DESCRIPTORS_*.csv`) are cut from the
OC22 table and exercise the screening page.

---

## 7. What the app does not do

- It does not predict conversion, selectivity or yield from a material's
  composition or surface descriptors.
- It is not a plant design or a cost estimate: no flowsheet, no cash-flow
  model, no tax.
- Its CO₂ balance is gate-to-gate, not a full life-cycle assessment.
- The equilibrium limit is for an ideal gas with a fresh CO₂/H₂ feed.
- Electrolysis has the economics only.

---

## 8. Glossary

| Term | Meaning |
|---|---|
| Abatement cost (MAC) | Extra cost over the conventional product, per tonne of CO₂ avoided. |
| Net abatement | CO₂ kept out of the atmosphere per kg of product, after end-of-life release and the emissions of the plant's electricity, hydrogen, heat and capture. |
| Per-pass conversion | Share of the CO₂ entering the reactor that reacts in one pass. |
| Carbon per pass | Per-pass conversion × selectivity: the share that becomes product in one pass. |
| Equilibrium limit | The most carbon per pass that thermodynamics allows at a temperature and pressure. |
| Overall yield | Share of the fed CO₂ that ends up as product after recycling. |
| Space-time yield | kg of product per kg of catalyst per hour. |
| Break-even grid intensity | Electricity carbon intensity at which the route stops removing CO₂. |
| Levelised cost (LCOP) | Cost of one kg of product, with the investment spread over the plant's life. |
| Descriptor (dE_X) | DFT energy change when X is added to an oxide surface, without a gas-phase reference. |

---

## 9. If something looks wrong

- **The footer shows an old version**: the hosting service did not restart
  after an update. *Manage app → Reboot app*.
- **A file is rejected**: the red message names the row and the reason (a
  missing column, an empty value, a number out of range). Nothing is repaired
  silently.
- **"above the equilibrium limit"**: check conversion, selectivity, reactor
  temperature and pressure; a laboratory value may also come from a
  non-steady state or a feed with CO.
- **Methane or CO show a yellow warning**: their catalyst and loop starting
  values are those of the methanol plant. Replace them with your own.
