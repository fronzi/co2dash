"""
Pilot-laboratory measurements of thermal CO2 hydrogenation catalysts.

A pilot group measures a few oxide catalysts in its own reactor. This module
reads their table, checks every row, and turns each catalyst into the inputs
the decision layer needs, so that the verdict and the catalyst headroom can be
computed WITH THE GROUP'S OWN NUMBERS instead of literature or assumptions.

TABLE (CSV, one row per measurement)
    required  catalyst_id, temperature_k, pressure_bar, h2_co2,
              co2_conversion, selectivity
    optional  formula (oxide, e.g. In2O3 or ZnZrO3: links to the OC22 table),
              dopant, ghsv_nl_h_gcat, sty_kg_kg_h, time_on_stream_h,
              replicate, source
    Conversion and selectivity are fractions; values above 1 are read as
    percent and divided by 100, with a warning.

CHECKS (a row that fails is reported and left out; nothing is repaired)
    missing or non-numeric required value; temperature 300-900 K; pressure
    0.5-500 bar; H2/CO2 0.5-20; conversion and selectivity 0-1; carbon to
    methanol per pass above the ideal-gas equilibrium limit at the row's
    temperature, pressure and feed (equilibrium.py) -> flagged as
    'above equilibrium': a measurement error, a non-steady state or a feed
    that is not CO2/H2 only.

SUMMARY PER CATALYST
    All valid rows of a catalyst, at every condition, are kept. The summary
    uses the condition (temperature, pressure, feed) with the most rows; at
    that condition it gives the mean and the sample standard deviation over
    rows (n >= 2) of conversion, selectivity and space-time yield. Rows at
    other conditions are listed, not averaged in. No row is chosen for being
    the best.

LIMITS
    A laboratory reactor is not a plant loop: per-pass conversion depends on
    space velocity, and a value measured at one GHSV does not carry over.
    Deactivation is reported (first and last time on stream) but not turned
    into a catalyst lifetime.
"""
from __future__ import annotations

import csv
import io
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

REQUIRED = ("catalyst_id", "temperature_k", "pressure_bar", "h2_co2",
            "co2_conversion", "selectivity")
OPTIONAL = ("formula", "dopant", "ghsv_nl_h_gcat", "sty_kg_kg_h",
            "time_on_stream_h", "replicate", "source")
RANGES = {"temperature_k": (300.0, 900.0), "pressure_bar": (0.5, 500.0),
          "h2_co2": (0.5, 20.0)}
MAX_ROWS = 5000

TEMPLATE_CSV = ",".join(REQUIRED + OPTIONAL) + "\n"


class PilotError(ValueError):
    """A pilot table that cannot be read at all."""


@dataclass
class Row:
    line: int
    catalyst_id: str
    temperature_k: float
    pressure_bar: float
    h2_co2: float
    co2_conversion: float
    selectivity: float
    formula: str = ""
    dopant: str = ""
    ghsv: Optional[float] = None
    sty: Optional[float] = None
    tos_h: Optional[float] = None
    source: str = ""
    per_pass: float = 0.0
    equilibrium_limit: Optional[float] = None
    flags: List[str] = field(default_factory=list)


@dataclass
class CatalystSummary:
    catalyst_id: str
    formula: str
    dopant: str
    n_rows: int
    n_conditions: int
    temperature_k: float
    pressure_bar: float
    h2_co2: float
    n_at_condition: int
    co2_conversion: float
    co2_conversion_sd: Optional[float]
    selectivity: float
    selectivity_sd: Optional[float]
    sty_kg_kg_h: Optional[float]
    per_pass: float
    equilibrium_limit: Optional[float]
    share_of_equilibrium: Optional[float]
    rows_above_equilibrium: int
    conversion_first_last_tos: Optional[tuple] = None


def _num(raw: str) -> Optional[float]:
    raw = (raw or "").strip()
    if raw == "":
        return None
    v = float(raw)
    if not math.isfinite(v):
        raise ValueError("not a finite number")
    return v


def read_pilot_table(text: str):
    """(rows, rejected, warnings). `rejected` lists (line, reason)."""
    from .equilibrium import methanol_equilibrium
    rdr = csv.DictReader(io.StringIO(text))
    if rdr.fieldnames is None:
        raise PilotError("the file is empty.")
    cols = [c.strip() for c in rdr.fieldnames]
    missing = [c for c in REQUIRED if c not in cols]
    if missing:
        raise PilotError(f"missing column(s): {', '.join(missing)}. "
                         f"Required: {', '.join(REQUIRED)}.")
    rows, rejected, warnings = [], [], []
    eq_cache: Dict[tuple, float] = {}
    for i, raw in enumerate(rdr, start=2):
        if i - 1 > MAX_ROWS:
            raise PilotError(f"more than {MAX_ROWS} rows.")
        r = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        if not any(r.values()):
            continue
        try:
            if not r.get("catalyst_id"):
                raise ValueError("catalyst_id is empty")
            vals = {}
            for c in REQUIRED[1:]:
                v = _num(r.get(c, ""))
                if v is None:
                    raise ValueError(f"{c} is empty")
                vals[c] = v
            for c in ("co2_conversion", "selectivity"):
                if vals[c] > 1.0:
                    if vals[c] <= 100.0:
                        warnings.append(f"line {i}: {c} {vals[c]:g} read as percent")
                        vals[c] /= 100.0
                    else:
                        raise ValueError(f"{c} {vals[c]:g} is above 100")
                if vals[c] < 0:
                    raise ValueError(f"{c} is negative")
            for c, (lo, hi) in RANGES.items():
                if not lo <= vals[c] <= hi:
                    raise ValueError(f"{c} {vals[c]:g} outside {lo:g}-{hi:g}")
            row = Row(i, r["catalyst_id"], vals["temperature_k"], vals["pressure_bar"],
                      vals["h2_co2"], vals["co2_conversion"], vals["selectivity"],
                      formula=r.get("formula", ""), dopant=r.get("dopant", ""),
                      ghsv=_num(r.get("ghsv_nl_h_gcat", "")),
                      sty=_num(r.get("sty_kg_kg_h", "")),
                      tos_h=_num(r.get("time_on_stream_h", "")),
                      source=r.get("source", ""))
        except ValueError as exc:
            rejected.append((i, str(exc)))
            continue
        row.per_pass = row.co2_conversion * row.selectivity
        key = (round(row.temperature_k, 2), round(row.pressure_bar, 3), round(row.h2_co2, 3))
        if key not in eq_cache:
            try:
                eq_cache[key] = methanol_equilibrium(*key).methanol_per_co2
            except (ValueError, ArithmeticError):
                eq_cache[key] = None
        row.equilibrium_limit = eq_cache[key]
        if row.equilibrium_limit is not None and row.per_pass > row.equilibrium_limit + 1e-9:
            row.flags.append("above equilibrium")
        rows.append(row)
    if not rows and not rejected:
        raise PilotError("the file has a header but no rows.")
    return rows, rejected, warnings


def _mean_sd(v):
    v = [x for x in v if x is not None]
    if not v:
        return None, None
    m = sum(v) / len(v)
    sd = (math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else None)
    return m, sd


def summarise(rows: List[Row]) -> List[CatalystSummary]:
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r.catalyst_id].append(r)
    out = []
    for cid, rs in sorted(by_cat.items()):
        cond = Counter((r.temperature_k, r.pressure_bar, r.h2_co2) for r in rs)
        (T, P, h), n = sorted(cond.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        at = [r for r in rs if (r.temperature_k, r.pressure_bar, r.h2_co2) == (T, P, h)]
        x, xsd = _mean_sd([r.co2_conversion for r in at])
        s, ssd = _mean_sd([r.selectivity for r in at])
        sty, _ = _mean_sd([r.sty for r in at])
        per_pass = x * s
        lim = at[0].equilibrium_limit
        tos = sorted((r for r in at if r.tos_h is not None), key=lambda r: r.tos_h)
        if tos and tos[0].tos_h == tos[-1].tos_h:
            tos = []                       # replicates at one time: no trend to show
        out.append(CatalystSummary(
            catalyst_id=cid, formula=rs[0].formula, dopant=rs[0].dopant,
            n_rows=len(rs), n_conditions=len(cond), temperature_k=T,
            pressure_bar=P, h2_co2=h, n_at_condition=n, co2_conversion=x,
            co2_conversion_sd=xsd, selectivity=s, selectivity_sd=ssd,
            sty_kg_kg_h=sty, per_pass=per_pass, equilibrium_limit=lim,
            share_of_equilibrium=(per_pass / lim if lim else None),
            rows_above_equilibrium=sum("above equilibrium" in r.flags for r in rs),
            conversion_first_last_tos=((tos[0].tos_h, tos[0].co2_conversion,
                                        tos[-1].tos_h, tos[-1].co2_conversion)
                                       if len(tos) >= 2 else None)))
    return out


def scenario_for(base, summary: CatalystSummary):
    """The user's scenario with this catalyst's measured conversion,
    selectivity and (if measured) space-time yield. Reactor temperature is set
    to the measured one so the equilibrium limit refers to it; the loop
    pressure stays the scenario's."""
    import dataclasses
    upd = {"co2_conversion": summary.co2_conversion, "selectivity": summary.selectivity,
           "reactor_temperature_k": summary.temperature_k}
    if summary.sty_kg_kg_h:
        upd["space_time_yield"] = summary.sty_kg_kg_h
    return dataclasses.replace(base, **upd)
