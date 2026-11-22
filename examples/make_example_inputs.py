"""
Write the example input files for the app: three thermal methanol scenarios
with different verdicts, and three oxide descriptor tables.

    python examples/make_example_inputs.py

SCENARIOS. All three are the methanol plant of Perez-Fortes & Tzimas, JRC
EUR 27629 EN (2016), as encoded and checked in co2dash.validation_thermal.
Only the electricity changes. Prices are EUR 2014 as published: read every '$'
the app shows as EUR 2014. The verdicts below are at a carbon price of 300 per
tonne (the app's starting value) and were computed, not assumed; this script
prints them.

DESCRIPTOR TABLES. Every row is copied unchanged from the table computed in
this project (data/public/oxide_descriptors_uma-s-1p2p1-oc22_v2.csv; UMA,
task oc22). No value is invented or altered; the three files differ only in
which rows they contain. The values are unreferenced total-energy differences,
not adsorption energies, and they did not improve the yield model
(docs/OXIDE_DESCRIPTORS.md).
"""
from __future__ import annotations

import csv
import dataclasses
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from co2dash.config import load_scenario_text                       # noqa: E402
from co2dash.decision import assess                                 # noqa: E402
from co2dash.descriptors import builtin_table_path, coverage, load_descriptor_table  # noqa: E402
from co2dash.energy import COUNTRY_PROFILES                         # noqa: E402
from co2dash.reactions import get_route                             # noqa: E402
from co2dash.report import scenario_to_yaml                         # noqa: E402
from co2dash.validation_thermal import jrc_scenario                 # noqa: E402

CARBON_PRICE = 0.300          # per kg CO2, i.e. 300 per tonne

BASE = ("Methanol plant of Perez-Fortes & Tzimas, JRC EUR 27629 EN (2016), from "
        "co2dash.validation_thermal.jrc_scenario(). Prices are EUR 2014 as "
        "published: read every '$' the app shows as EUR 2014.\n")

SCENARIOS = {
    "example_SCENARIO_thermal_A_EU-grid.yaml": (
        dict(grid_intensity=COUNTRY_PROFILES["EU"].grid_intensity.value),
        BASE + "CHANGED: electrolyser on the EU average grid, 0.213 kg CO2/kWh "
        "(Ember Global Electricity Review 2025, data year 2024). Electricity "
        "price as published (95.09 EUR/MWh)."),
    "example_SCENARIO_thermal_B_wind_published-price.yaml": (
        dict(grid_intensity=COUNTRY_PROFILES["RENEWABLE-WIND"].grid_intensity.value),
        BASE + "CHANGED: dedicated onshore wind, 0.011 kg CO2e/kWh (IPCC AR5 WGIII "
        "Annex III, lifecycle median). Electricity price as published "
        "(95.09 EUR/MWh)."),
    "example_SCENARIO_thermal_C_wind_HYPOTHETICAL-cheap-power.yaml": (
        dict(grid_intensity=COUNTRY_PROFILES["RENEWABLE-WIND"].grid_intensity.value,
             c_elec=0.030),
        BASE + "CHANGED: dedicated onshore wind, 0.011 kg CO2e/kWh (IPCC AR5 WGIII "
        "Annex III, lifecycle median), and a HYPOTHETICAL electricity price of "
        "0.030 per kWh. That price is a what-if input chosen to show a "
        "favourable case. It is not a quoted or measured price."),
}

DESCRIPTOR_FILES = {
    "example_DESCRIPTORS_A_complete_surfaces.csv":
        ("the surfaces that have all four descriptors of the thermal route",
         lambda rows, full: [r for r in rows if (r["formula"], r["facet"]) in full]),
    "example_DESCRIPTORS_B_active_oxides.csv":
        ("In2O3, ZnO and ZrO2 only",
         lambda rows, full: [r for r in rows if r["formula"] in ("In2O3", "ZnO", "ZrO2")]),
    "example_DESCRIPTORS_C_benchmarked_only.csv":
        ("all nine oxides, without the oxygen-vacancy rows (the one descriptor "
         "that has no benchmark); every surface is then incomplete for the route",
         lambda rows, full: [r for r in rows if r["descriptor"] != "dE_vacO"]),
}


def main() -> None:
    base = jrc_scenario()
    for name, (changes, header) in SCENARIOS.items():
        s = dataclasses.replace(base, **changes)
        text = scenario_to_yaml(s, header=header)
        with open(os.path.join(HERE, name), "w", encoding="utf8") as fh:
            fh.write(text)
        loaded, reg = load_scenario_text(text)            # exactly as the app reads it
        a = assess(loaded, CARBON_PRICE, registry=reg)
        print(f"{name}\n   verdict: {a.verdict}; P(net abatement > 0) "
              f"{a.p_net_positive:.0%}; P(MAC < 300/t) {a.p_feasible:.0%}; "
              f"net {a.kpis['net_abatement_kg_per_kg']:+.2f} kg CO2/kg; "
              f"MAC median {a.mac_median_per_t:,.0f} per t")

    with open(builtin_table_path(), newline="", encoding="utf8") as fh:
        rdr = csv.DictReader(fh)
        cols, rows = rdr.fieldnames, list(rdr)
    need = set(get_route("methanol_thermal").descriptors)
    have = {}
    for r in rows:
        have.setdefault((r["formula"], r["facet"]), set()).add(r["descriptor"])
    full = {k for k, v in have.items() if need <= v}
    for name, (what, pick) in DESCRIPTOR_FILES.items():
        sel = pick(rows, full)
        path = os.path.join(HERE, name)
        with open(path, "w", newline="", encoding="utf8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(sel)
        recs, warns = load_descriptor_table(open(path, encoding="utf8").read())
        cov = coverage(recs, get_route("methanol_thermal").descriptors)
        print(f"{name}\n   {what}: {len(recs)} rows, {len(cov)} surfaces, "
              f"{sum(c['complete'] for c in cov)} complete, {len(warns)} warnings")


if __name__ == "__main__":
    main()
