"""
Export layer: turn an Assessment into things that leave the application.

    scenario_to_yaml    the inputs, in the format the loader reads back
    build_manifest      machine-readable run record (what, with what, by which code)
    decision_brief      a short Markdown report for a person
    export_bundle       all of the above in one .zip, plus the plotted data

Rules followed here:
  * nothing is invented: a field that is not known is written as
    "unavailable" (code revision without git, checksum without a file);
  * every number in the brief is read from the Assessment, never recomputed
    with a second formula;
  * the limits of the method are part of the report, not an appendix that can
    be cut off.
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import io
import json
import os
import platform
import subprocess
import uuid
import zipfile
from typing import Dict, List, Optional

import numpy as np
import yaml

from . import __version__ as _VERSION  # noqa: F401  (set in __init__)
from .decision import Assessment, _jsonable
from .schema import REACTIONS
from .techno_economic import Scenario

MANIFEST_SCHEMA_VERSION = 1

FIELD_UNITS: Dict[str, str] = {
    "n_electrons": "e- per molecule", "molar_mass_prod": "kg/mol",
    "m_co2": "kg CO2/kg product", "m_h2": "kg H2/kg product",
    "faradaic_efficiency": "fraction", "cell_voltage": "V",
    "capex_total": "USD", "annual_production_kg": "kg/yr",
    "opex_fix_per_yr": "USD/yr", "disc_rate": "1/yr", "lifetime_yr": "yr",
    "c_co2": "USD/kg CO2", "c_elec": "USD/kWh", "c_h2": "USD/kg H2",
    "lcop_conventional": "USD/kg product", "grid_intensity": "kg CO2/kWh",
    "e_capture": "kg CO2/kg product", "e_process": "kg CO2/kg product",
    "release_fraction": "fraction", "rectifier_eff": "fraction",
    # thermal route
    "h2_per_carbon": "mol H2/mol CO2", "co2_conversion": "fraction per pass",
    "selectivity": "fraction", "space_time_yield": "kg product/(kg catalyst h)",
    "catalyst_lifetime_h": "h", "purge_fraction": "fraction of recycle",
    "pressure_bar": "bar", "p_feed_co2_bar": "bar", "p_feed_h2_bar": "bar",
    "loop_pressure_drop_bar": "bar", "compression_temperature_k": "K",
    "compressor_efficiency": "fraction (isothermal)", "e_elec_other": "kWh/kg product",
    "h2_elec_kwh_per_kg": "kWh/kg H2", "c_catalyst": "USD/kg catalyst",
    "h2_carbon_intensity": "kg CO2e/kg H2", "other_variable_cost": "USD/kg product",
    "heat_kwh_per_kg": "kWh(th)/kg product", "c_heat": "USD/kWh(th)",
    "heat_carbon_intensity": "kg CO2/kWh(th)",
    "reactor_temperature_k": "K",
    "loop_capex_share": "fraction", "capex_scaling_exponent": "-",
    "capex_reference_per_pass": "fraction",
}

COST_TERM_LABELS: Dict[str, str] = {
    "capital": "Annualised capital", "fixed_om": "Fixed O&M", "co2_feed": "CO₂ feed",
    "electricity": "Electricity", "hydrogen": "Hydrogen (purchased)",
    "catalyst": "Catalyst replacement", "heat": "Process heat (external)",
    "other_variable": "Other variable costs and credits",
}

THERMAL_METHOD_LIMITS: List[str] = [
    "Decision support for prioritisation, not a plant cost estimate. Do not "
    "quote a single MAC as a project cost.",
    "Capital is levelised with a capital-recovery factor. There is no cash-flow "
    "model, tax, depreciation, financing structure or construction schedule.",
    "The synthesis loop is a steady-state mass balance with one purge, not a "
    "flowsheet. CO from the reverse water-gas shift is treated as recycled, "
    "unconverted carbon, so selectivity costs recycle and not feed. The overall "
    "yield is an upper bound: other losses are not modelled.",
    "The per-pass conversion is compared with the chemical-equilibrium limit at "
    "the reactor temperature and loop pressure (ideal gas, fresh CO2/H2 feed, "
    "no fugacity corrections); the limit is not compared with a published "
    "equilibrium table. The reactor temperature is an input.",
    "The investment depends on the catalyst only through the loop share you "
    "enter (cost-capacity scaling with the gas flow through the reactor); the "
    "starting share comes from one published plant.",
    "Compression electricity is ideal-gas, isothermal, divided by an efficiency, "
    "and gross: heat integration and power recovered from reaction heat or purge "
    "gas are not modelled. Process heat is not derived: external heat is an "
    "input, zero unless you enter it. Cooling is not modelled.",
    "Conversion, selectivity, space-time yield and catalyst lifetime are inputs. "
    "They are never predicted from surface descriptors.",
    "Net abatement is a gate-to-gate balance: stored CO2 (reduced by the "
    "end-of-life release fraction) minus electricity, hydrogen, capture and "
    "process emissions as entered. It is not an ISO 14040/14044 life-cycle "
    "assessment. Methanol burned as a fuel has a release fraction of 1.",
    "A MAC median is taken over the Monte-Carlo draws with positive net "
    "abatement only; the share of excluded draws is reported next to it.",
    "The verdict words are thresholds on probabilities (stated in the report), "
    "a convention of this tool rather than a statistical test.",
]


def method_limits(scenario) -> List[str]:
    """The limitations that apply to the model this scenario runs on."""
    return (THERMAL_METHOD_LIMITS if getattr(scenario, "ROUTE", "") == "thermal"
            else METHOD_LIMITS)

# What the method does not cover. Shipped with every report.
METHOD_LIMITS: List[str] = [
    "Decision support for prioritisation, not a plant cost estimate. Do not "
    "quote a single MAC as a project cost.",
    "Capital is levelised with a capital-recovery factor. There is no cash-flow "
    "model, tax, depreciation, financing structure or construction schedule.",
    "Faradaic efficiency is an input. It is never predicted from descriptors.",
    "CAPEX is an estimated input unless you supplied a costed design. Which "
    "input dominates the spread is computed per scenario (sensitivity tab), "
    "not assumed.",
    "Net abatement is a gate-to-gate balance: stored CO2 (reduced by the "
    "end-of-life release fraction) minus electricity, capture and process "
    "emissions as entered. It is not an ISO 14040/14044 life-cycle assessment "
    "and includes no upstream, construction or displacement effects.",
    "Stability, degradation, product separation purity, CO2 single-pass "
    "conversion and capacity factor are not modelled explicitly.",
    "A MAC median is taken over the Monte-Carlo draws with positive net "
    "abatement only; the share of excluded draws is reported next to it.",
    "The verdict words are thresholds on probabilities (stated in the report), "
    "a convention of this tool rather than a statistical test.",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reaction_key(s: Scenario) -> Optional[str]:
    """'co' | 'formate' | 'methanol' if the stoichiometry matches a built-in
    reaction exactly, else None."""
    if getattr(s, "ROUTE", "") == "thermal":
        from .reactions import THERMAL, routes_of_kind
        for key, rt in routes_of_kind(THERMAL).items():
            rx = rt.reaction
            if (abs(s.molar_mass_prod - rx.molar_mass_prod) < 1e-12
                    and abs(s.m_co2 - rx.kg_co2_per_kg_prod) < 1e-12
                    and abs(s.m_h2 - rx.kg_h2_per_kg_prod) < 1e-12):
                return key
        return None
    names = {"CO2 -> CO (2e-)": "co", "CO2 -> HCOOH (2e-)": "formate",
             "CO2 -> CH3OH (6e-)": "methanol"}
    for name, r in REACTIONS.items():
        if (abs(s.n_electrons - r.n_electrons) < 1e-12
                and abs(s.molar_mass_prod - r.molar_mass_prod) < 1e-12
                and abs(s.m_co2 - r.kg_co2_per_kg_prod) < 1e-12):
            return names.get(name)
    return None


def scenario_to_yaml(s: Scenario, registry=None, header: str = "") -> str:
    """Serialise a scenario in the loader's format, so an analysis can be
    reloaded exactly.

    With a registry, each field keeps its value/std/tier/source and the CURRENT
    value from `s` (which may differ from the loaded one after a grid-region or
    DFT-voltage override; such fields are marked in `note`). Without one, plain
    scalars are written: on reload they are treated as ESTIMATED with a 40%
    relative floor, which is wider than the generic what-if spreads — the
    header says so.
    """
    import dataclasses
    doc: Dict[str, object] = {}
    rk = reaction_key(s)
    thermal = getattr(s, "ROUTE", "") == "thermal"
    derived = ({"molar_mass_prod", "m_co2", "m_h2", "h2_per_carbon"} if thermal
               else {"n_electrons", "molar_mass_prod", "m_co2"}) if rk else set()
    if rk:
        doc["reaction"] = rk
    for f in dataclasses.fields(type(s)):
        if f.name in derived:
            continue
        v = float(getattr(s, f.name))
        q = registry.entries.get(f.name) if registry is not None else None
        if q is None or (q.source == "literal-in-config" and q.std == 0.0):
            doc[f.name] = v
            continue
        rec = {"value": v, "std": float(q.std), "tier": q.tier.name,
               "source": q.source}
        if q.unit:
            rec["unit"] = q.unit
        note = q.note
        if abs(v - q.value) > 1e-12 * max(1.0, abs(q.value)):
            extra = (f"value overridden in the app (file had {q.value:g}); "
                     f"std, tier and source describe the file value")
            note = f"{note}; {extra}" if note else extra
        if note:
            rec["note"] = note
        doc[f.name] = rec
    lines = [f"# {ln}" for ln in header.splitlines()] if header else []
    if registry is None:
        lines.append("# Plain scalars: no uncertainty or source was declared. "
                     "On reload each is treated as tier ESTIMATED (40% relative "
                     "floor). Add {value, std, tier, source} to make it defensible.")
    return "\n".join(lines + [yaml.safe_dump(doc, sort_keys=False,
                                             allow_unicode=True, width=1000)])


def code_revision(repo_root: Optional[str] = None) -> Dict[str, str]:
    """Git commit and dirty status, or an explicit 'unavailable'."""
    root = repo_root or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "..", "..")
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, timeout=5,
                             capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, timeout=5,
                               capture_output=True, text=True).stdout.strip()
    except Exception:
        sha, dirty = "", ""
    if not sha:
        return {"commit": "unavailable", "status": "unavailable (no git metadata)"}
    return {"commit": sha,
            "status": "dirty (uncommitted changes present)" if dirty else "clean"}


def _environment() -> Dict[str, str]:
    from importlib import metadata
    env = {"python": platform.python_version(), "platform": platform.platform(),
           "floating_point": "IEEE-754 double (numpy float64)"}
    for pkg in ("numpy", "scipy", "SALib", "pandas", "PyYAML", "streamlit", "plotly"):
        try:
            env[pkg] = metadata.version(pkg)
        except Exception:
            env[pkg] = "not installed"
    return env


def build_manifest(a: Assessment, scenario: Scenario,
                   inputs: Optional[List[Dict[str, str]]] = None,
                   kpi_origin: Optional[Dict[str, str]] = None,
                   warnings: Optional[List[str]] = None,
                   registry=None, repo_root: Optional[str] = None) -> dict:
    """Machine-readable record of one assessment.

    `inputs` lists what the user supplied: dicts with `role`, `name` and, for
    files, `sha256` and `bytes`. `kpi_origin` says which performance fields
    were model-derived and which were assumed.
    """
    import dataclasses
    fields = {}
    thermal = getattr(scenario, "ROUTE", "") == "thermal"
    for f in dataclasses.fields(type(scenario)):
        rec = {"value": float(getattr(scenario, f.name)),
               "unit": FIELD_UNITS.get(f.name, "")}
        q = registry.entries.get(f.name) if registry is not None else None
        if q is not None:
            rec.update(tier=q.tier.name, source=q.source,
                       effective_std=float(q.effective_std()))
        else:
            rec.update(tier="not declared", source="not declared")
        fields[f.name] = rec
    return _jsonable({
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "run_id": str(uuid.uuid4()),
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "software": {"name": "co2dash", "version": _VERSION},
        "code_revision": code_revision(repo_root),
        "inputs": {"label": a.label, "files": inputs or [],
                   "reaction": reaction_key(scenario) or "custom stoichiometry",
                   "scenario": fields,
                   "carbon_price_usd_per_kg_co2": a.carbon_price_usd_per_kg,
                   "kpi_origin": kpi_origin or {}},
        "method": {
            "route": "thermal" if thermal else "electrochemical",
            "model": ("synthesis-loop mass balance + levelised cost (CRF) + "
                      "gate-to-gate CO2 balance + MAC; see co2dash/thermal.py"
                      if thermal else
                      "levelised cost (CRF) + gate-to-gate CO2 balance + MAC; "
                      "see docs/METHODS.md"),
            "uncertainty": "Monte-Carlo propagation of input distributions",
            "distribution_basis": a.distribution_basis,
            "distributions": {k: {"kind": v[0], "p1": v[1], "p2": v[2]}
                              for k, v in a.distributions.items()},
            "distribution_parameters": "normal: mean, sd | lognormal: median, "
                                       "geometric sd | uniform: low, high",
            "verdict_thresholds": a.to_dict()["thresholds"],
        },
        "randomness": {"generator": "numpy.random.default_rng (PCG64)",
                       "seed": a.seed, "n_draws": a.n_mc},
        "environment": _environment(),
        "outputs": a.to_dict(),
        "validation": {
            "checks_on_this_run": "none beyond input parsing and range checks",
            "engine_validation": (
                "see docs/VALIDATION_THERMAL.md (mass, climate and "
                "variable-cost balance of one published plant reproduced "
                "from its own inputs); that validates the equations, not "
                "these inputs" if thermal else
                "see docs/VALIDATION.md (independent reproduction of two "
                "published TEAs); that validates the equations, not these "
                "inputs"),
            "warnings": warnings or [],
            "limitations": method_limits(scenario),
        },
    })


# ----------------------------------------------------------------- the brief
def _money(x: Optional[float], unit: str = "$/t CO₂", nd: int = 0) -> str:
    if x is None or not np.isfinite(x):
        return "not defined (no net abatement)"
    return f"{x:,.{nd}f} {unit}"


def decision_brief(a: Assessment, scenario: Scenario, manifest: dict,
                   recommendation_steps: Optional[List[str]] = None) -> str:
    """A short Markdown report: answer first, then evidence, inputs and limits."""
    k, be, pl = a.kpis, a.breakevens, a.plant
    cp_t = a.carbon_price_usd_per_kg * 1000.0
    L: List[str] = []
    L.append(f"# CO₂ utilisation decision brief — {a.label or 'scenario'}")
    L.append("")
    L.append(f"Generated {manifest['created_at']} · co2dash {manifest['software']['version']} "
             f"· run `{manifest['run_id']}` · code `{manifest['code_revision']['commit'][:12]}` "
             f"({manifest['code_revision']['status']})")
    L.append("")
    L.append("## Answer")
    L.append("")
    L.append(f"**{a.verdict}** at a carbon price of {cp_t:,.0f} $/t CO₂.")
    L.append("")
    L.append(f"- Probability the route removes CO₂ at all, P(net > 0): **{a.p_net_positive:.0%}**")
    L.append(f"- Probability its abatement cost is below the carbon price, "
             f"P(MAC < price): **{a.p_feasible:.0%}**")
    if np.isfinite(a.mac_median_per_t):
        L.append(f"- MAC, median of draws with positive net abatement: "
                 f"**{a.mac_median_per_t:,.0f} $/t CO₂** "
                 f"(5th–95th percentile {a.mac_p05_per_t:,.0f} to {a.mac_p95_per_t:,.0f}); "
                 f"{a.nonfinite_fraction:.1%} of draws had no net abatement and are excluded "
                 f"from these three numbers")
    else:
        L.append("- MAC: not defined — no Monte-Carlo draw had positive net abatement")
    L.append(f"- Uncertainty basis: {a.distribution_basis}, {a.n_mc:,} draws, seed {a.seed}")
    th = manifest["method"]["verdict_thresholds"]
    L.append("")
    L.append(f"Verdict convention: *Not climate-positive* if P(net > 0) < {th['p_net_gate']:.0%}; "
             f"otherwise *Feasible* if P(MAC < price) ≥ {th['p_feasible']:.0%}, "
             f"*Marginal* if ≥ {th['p_marginal']:.0%}, else *Not feasible at this price*.")
    origin = manifest["inputs"].get("kpi_origin") or {}
    if origin:
        L.append("")
        L.append("Origin of the performance inputs: "
                 + "; ".join(f"{f} — {o}" for f, o in sorted(origin.items())) + ".")

    L += ["", "## Nominal results (central inputs, no sampling)", "",
          "| quantity | value |", "|---|---|",
          f"| Levelised cost of product | {k['lcop_usd_per_kg']:.3f} $/kg |",
          f"| Conventional product price (input) | {scenario.lcop_conventional:.3f} $/kg |",
          f"| Electricity use | {k['e_elec_kwh_per_kg']:.2f} kWh/kg |",
          *([f"| Overall loop yield | {k['overall_yield']:.3f} |",
             f"| CO₂ fed | {k['co2_feed_kg_per_kg']:.3f} kg/kg product |",
             f"| H₂ fed | {k['h2_feed_kg_per_kg']:.4f} kg/kg product |",
             f"| Gas recycled | {k['recycle_mol_per_mol_product']:.1f} mol/mol product |"]
            if "overall_yield" in k else []),
          f"| Net abatement | {k['net_abatement_kg_per_kg']:+.3f} kg CO₂/kg product |",
          f"| Marginal abatement cost | {_money(k['mac_usd_per_tonne_co2'])} |"]

    c = a.costs
    L += ["", "## Where the cost comes from", "", "| term | $/kg product |", "|---|---|"]
    L += [f"| {COST_TERM_LABELS.get(name, name)} | {val:.3f} |" for name, val in c.items()]
    L += [f"| **Total (LCOP)** | **{sum(c.values()):.3f}** |"]

    def opt(x, fmt, none="does not exist for these inputs"):
        return none if x is None else fmt.format(x)
    L += ["", "## Break-even thresholds", "",
          "Each is the value of ONE input, the others fixed at their nominal values.", "",
          "| threshold | value |", "|---|---|",
          f"| Grid intensity for net abatement = 0 (input: {scenario.grid_intensity:.3f}) | "
          f"{opt(be['grid_intensity'], '{:.3f} kg CO₂/kWh')} |",
          f"| Carbon price at which the route breaks even | "
          f"{opt(be['carbon_price'] and be['carbon_price'] * 1000 if be['carbon_price'] is not None else None, '{:,.0f} $/t CO₂', 'not defined (no net abatement)')} |",
          f"| Electricity price for MAC = carbon price (input: {scenario.c_elec:.3f}) | "
          f"{opt(be['c_elec_for_carbon_price'], '{:.3f} $/kWh')} |",
          f"| Electricity price for cost parity with the conventional product | "
          f"{opt(be['c_elec_for_parity'], '{:.3f} $/kWh')} |",
          f"| Cost premium over the conventional product | {be['green_premium']:+.3f} $/kg"
          + (f" ({be['green_premium_fraction']:+.0%})" if be['green_premium_fraction'] is not None else "")
          + " |"]

    L += ["", "## What each lever must reach, moved alone", "",
          "Central-estimate crossing (about a 50% chance), not a guarantee.", "",
          "| lever | now | needed |", "|---|---|---|"]
    for t in a.targets:
        need = ("already viable at nominal inputs" if t.already_viable
                else f"{t.target:.3g}" if t.reachable and t.target is not None
                else "not reachable with this lever alone")
        L.append(f"| {t.label} | {t.current:.3g} | {need} |")

    L += ["", f"## At plant scale ({pl['product_t_per_yr']:,.0f} t product per year, as entered)", "",
          "| quantity | value |", "|---|---|",
          f"| CO₂ fed | {pl['co2_feed_t_per_yr']:,.0f} t/yr |",
          f"| Net CO₂ abated | {pl['net_abatement_t_per_yr']:,.0f} t/yr |",
          f"| Electricity | {pl['electricity_GWh_per_yr']:,.1f} GWh/yr "
          f"(annual mean {pl['mean_power_MW']:,.1f} MW) |",
          f"| Cost premium over the conventional product | "
          f"{pl['cost_premium_usd_per_yr'] / 1e6:+,.2f} M$/yr |"]

    if recommendation_steps:
        L += ["", "## Recommended next steps", ""]
        L += [f"- {s}" for s in recommendation_steps]

    L += ["", "## Inputs and where they came from", "",
          "| field | value | unit | tier | source |", "|---|---|---|---|---|"]
    for name, rec in manifest["inputs"]["scenario"].items():
        src = str(rec["source"]).replace("|", "/")
        L.append(f"| {name} | {rec['value']:.6g} | {rec['unit']} | {rec['tier']} | {src} |")
    files = manifest["inputs"]["files"]
    if files:
        L += ["", "Files supplied:", ""]
        L += [f"- {f.get('role', '')}: `{f.get('name', '')}`"
              + (f" — sha256 `{f['sha256'][:16]}…`" if f.get("sha256") else "")
              for f in files]

    warns = manifest["validation"]["warnings"]
    if warns:
        L += ["", "## Warnings raised on this run", ""] + [f"- {w}" for w in warns]

    L += ["", "## Limits of this analysis", ""] + [f"- {m}" for m in method_limits(scenario)]
    L += ["", "## Reproduce", "",
          "The bundle contains `scenario.yaml` (reload it in the app) and "
          "`manifest.json` (inputs, distributions, seed, software versions). "
          "Same inputs, seed and versions give the same numbers; bit-for-bit "
          "identity across machines has not been tested.", ""]
    return "\n".join(L)


def mc_percentile_csv(a: Assessment) -> str:
    """Percentiles of the Monte-Carlo outputs, as plotted. MAC percentiles are
    over draws with positive net abatement (finite MAC) only."""
    qs = [1, 5, 10, 25, 50, 75, 90, 95, 99]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["percentile", "mac_usd_per_t_co2_finite_draws_only",
                "net_abatement_kg_co2_per_kg", "lcop_usd_per_kg"])
    mac = a.mc_samples.get("mac", np.array([]))
    mac = mac[np.isfinite(mac)]
    net = a.mc_samples.get("net_abatement", np.array([]))
    cost = a.mc_samples.get("lcop", np.array([]))
    for q in qs:
        w.writerow([q,
                    f"{np.percentile(mac, q) * 1000:.4f}" if mac.size else "not defined",
                    f"{np.percentile(net, q):.6f}" if net.size else "not computed",
                    f"{np.percentile(cost, q):.6f}" if cost.size else "not computed"])
    return buf.getvalue()


def export_bundle(a: Assessment, scenario: Scenario, manifest: dict, brief_md: str,
                  registry=None, extra_files: Optional[Dict[str, str]] = None) -> bytes:
    """A .zip with the brief, the manifest, the reloadable scenario, the
    Monte-Carlo percentiles and any extra text files (e.g. comparison tables)."""
    files = {
        "decision_brief.md": brief_md,
        "manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False,
                                    allow_nan=False),
        "scenario.yaml": scenario_to_yaml(
            scenario, registry,
            header=f"co2dash scenario — {a.label}\nrun {manifest['run_id']}, "
                   f"{manifest['created_at']}"),
        "mc_percentiles.csv": mc_percentile_csv(a),
    }
    files.update(extra_files or {})
    manifest_sums = {name: sha256_bytes(text.encode("utf-8"))
                     for name, text in files.items()}
    files["SHA256SUMS.txt"] = "".join(f"{h}  {n}\n" for n, h in sorted(manifest_sums.items()))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()
