"""
Surface descriptors for oxide catalysts: one contract, several providers.

A descriptor is an energy of a defined surface (oxygen-vacancy formation,
adsorption of H, CO, OH ...). It can come from the user's own DFT, from a public
dataset, or from a pre-trained interatomic potential run offline. This module
does not compute any of them. It defines the record every provider must fill,
reads a table of such records, and answers three questions:

    coverage      which descriptors a route asks for are present, per surface
    applicability whether an ML-predicted value lies inside the model's
                  training domain, as far as that can be decided here
    window_rank   how far each surface is from a target window THE USER states

WHAT THIS DOES NOT DO
    It does not turn descriptors into conversion, selectivity or cost. No such
    relation is built in: for oxides it would have to be calibrated on measured
    catalysts, and none has been. `window_rank` orders surfaces by the user's
    own hypothesis and says so.

TABLE FORMAT (CSV, one row per surface and descriptor)
    material_id, formula, facet, termination, descriptor, value_eV, std_eV,
    origin, method, source, in_domain
  origin    DFT | ML | LITERATURE
  method    functional and U, or model name, version and task
            (e.g. "uma-s-1p2p1, task oc22")
  source    DOI, dataset id, or the file the value was computed from
  in_domain yes | no | blank (blank = not assessed)

OC22 DOMAIN RULE
    For rows whose method names the OC22 task, an adsorption descriptor is
    in-domain only if its adsorbate is one of the nine in OC22: H, O, N, C, OH,
    OOH, H2O, CO, O2 (Tran et al., ACS Catal. 13, 3066 (2023),
    doi:10.1021/acscatal.2c05426, Table 1). This is a necessary condition on the
    adsorbate, not a guarantee for a given oxide or facet. Whether
    oxygen-deficient slabs are represented in OC22 was NOT verified, so
    E_vac_O stays "not assessed" unless the row says otherwise.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

OC22_ADSORBATES = frozenset({"H", "O", "N", "C", "OH", "OOH", "H2O", "CO", "O2"})
ORIGINS = ("DFT", "ML", "LITERATURE")
REQUIRED_COLUMNS = ("material_id", "formula", "facet", "descriptor", "value_eV",
                    "origin", "method", "source")
MAX_ROWS = 20_000


class DescriptorError(ValueError):
    """A descriptor table that cannot be used. Written for the person who made
    the file."""


@dataclass(frozen=True)
class DescriptorRecord:
    material_id: str
    formula: str
    facet: str
    termination: str
    descriptor: str               # e.g. E_vac_O, E_ads_H
    value_ev: float
    std_ev: Optional[float]       # None: no uncertainty was supplied
    origin: str                   # one of ORIGINS
    method: str
    source: str
    in_domain: Optional[bool]     # None: not assessed

    @property
    def surface(self) -> str:
        t = f" {self.termination}" if self.termination else ""
        return f"{self.formula} {self.facet}{t} [{self.material_id}]"


def adsorbate_of(descriptor: str) -> Optional[str]:
    """'E_ads_CO' -> 'CO'; None for descriptors that are not adsorption energies."""
    d = descriptor.strip()
    if d.startswith("E_ads_") and len(d) > 6:
        return d[len("E_ads_"):]
    # 'dE_X': an unreferenced total-energy difference for adsorbate X (see
    # pipelines/compute_oxide_descriptors.py). 'dE_vacO' is not an adsorbate.
    if d.startswith("dE_") and len(d) > 3 and not d.startswith("dE_vac"):
        return d[len("dE_"):]
    return None


def oc22_domain(descriptor: str, method: str) -> Tuple[Optional[bool], str]:
    """(in_domain, reason) for a value predicted by a model on the OC22 task."""
    if "oc22" not in method.lower():
        return None, "method does not name the OC22 task; no rule applies"
    ads = adsorbate_of(descriptor)
    if ads is None:
        return None, ("not an adsorption energy; coverage of this quantity in "
                      "OC22 was not verified")
    if ads in OC22_ADSORBATES:
        return True, f"adsorbate {ads} is in the OC22 set"
    return False, (f"adsorbate {ads} is not in OC22 (H, O, N, C, OH, OOH, H2O, "
                   f"CO, O2): this value is an extrapolation")


def _parse_flag(raw: str) -> Optional[bool]:
    v = (raw or "").strip().lower()
    if v in ("", "na", "n/a", "not assessed"):
        return None
    if v in ("yes", "true", "1", "y"):
        return True
    if v in ("no", "false", "0", "n"):
        return False
    raise ValueError(f"in_domain must be yes, no or blank, not {raw!r}")


def load_descriptor_table(text: str) -> Tuple[List[DescriptorRecord], List[str]]:
    """Parse the CSV. Returns (records, warnings).

    Raises DescriptorError on a missing column, an unreadable number, an unknown
    origin, a missing method/source, or a duplicated (surface, descriptor) pair.
    Nothing is repaired or defaulted. A row whose `in_domain` is blank and whose
    method names the OC22 task gets the flag from `oc22_domain`; if the file
    says `yes` where that rule says no, the file is kept and a warning is
    returned.
    """
    rdr = csv.DictReader(io.StringIO(text))
    if rdr.fieldnames is None:
        raise DescriptorError("the file is empty.")
    cols = [c.strip() for c in rdr.fieldnames]
    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        raise DescriptorError(f"missing column(s): {', '.join(missing)}. "
                              f"Required: {', '.join(REQUIRED_COLUMNS)}.")
    records, warnings, seen = [], [], set()
    for i, raw in enumerate(rdr, start=2):
        if i - 1 > MAX_ROWS:
            raise DescriptorError(f"more than {MAX_ROWS} rows.")
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        where = f"row {i}"
        for c in ("material_id", "formula", "facet", "descriptor", "method", "source"):
            if not row.get(c):
                raise DescriptorError(f"{where}: `{c}` is empty. Every value needs "
                                      f"its surface, method and source.")
        origin = row["origin"].upper()
        if origin not in ORIGINS:
            raise DescriptorError(f"{where}: origin {row['origin']!r} is not one "
                                  f"of {', '.join(ORIGINS)}.")
        try:
            value = float(row["value_eV"])
            std = float(row["std_eV"]) if row.get("std_eV") else None
            flag = _parse_flag(row.get("in_domain", ""))
        except ValueError as exc:
            raise DescriptorError(f"{where}: {exc}") from exc
        if value != value or (std is not None and (std != std or std < 0)):
            raise DescriptorError(f"{where}: value or std is not a valid number.")
        if origin == "ML":
            rule, reason = oc22_domain(row["descriptor"], row["method"])
            if flag is None:
                flag = rule
            elif flag is True and rule is False:
                warnings.append(f"{where}: marked in-domain, but {reason}.")
        elif flag is None and origin == "DFT":
            flag = True                      # a direct calculation has no domain
        rec = DescriptorRecord(row["material_id"], row["formula"], row["facet"],
                               row.get("termination", ""), row["descriptor"], value,
                               std, origin, row["method"], row["source"], flag)
        key = (rec.surface, rec.descriptor)
        if key in seen:
            raise DescriptorError(f"{where}: {rec.descriptor} for {rec.surface} "
                                  f"appears twice. One value per surface and "
                                  f"descriptor; average or choose upstream.")
        seen.add(key)
        records.append(rec)
    if not records:
        raise DescriptorError("the file has a header but no rows.")
    return records, warnings


def by_surface(records: Iterable[DescriptorRecord]
               ) -> Dict[str, Dict[str, DescriptorRecord]]:
    out: Dict[str, Dict[str, DescriptorRecord]] = {}
    for r in records:
        out.setdefault(r.surface, {})[r.descriptor] = r
    return out


def coverage(records: Iterable[DescriptorRecord], required: Sequence[str]
             ) -> List[Dict[str, object]]:
    """Per surface: which required descriptors are present, which are missing,
    and how many of the present ones are extrapolations or unassessed."""
    rows = []
    for surf, d in by_surface(records).items():
        have = [k for k in required if k in d]
        rows.append({
            "surface": surf,
            "present": ", ".join(have) or "none",
            "missing": ", ".join(k for k in required if k not in d) or "none",
            "complete": len(have) == len(required),
            "out of domain": sum(1 for k in have if d[k].in_domain is False),
            "domain not assessed": sum(1 for k in have if d[k].in_domain is None),
        })
    return rows


def window_rank(records: Iterable[DescriptorRecord],
                windows: Dict[str, Tuple[float, float]]) -> List[Dict[str, object]]:
    """Order surfaces by distance from target windows supplied by the caller.

    The distance of one descriptor is 0 inside [lo, hi] and the gap to the
    nearest edge outside (eV); the score is the largest gap over the windows.
    A surface lacking any windowed descriptor is listed last with no score: it
    is not ranked on partial information. The windows are the user's
    hypothesis; this function attaches no chemistry to them.
    """
    ranked, unranked = [], []
    for surf, d in by_surface(records).items():
        if any(k not in d for k in windows):
            unranked.append({"surface": surf, "score (eV)": None,
                             "note": "missing " + ", ".join(k for k in windows if k not in d)})
            continue
        gaps = {k: max(lo - d[k].value_ev, d[k].value_ev - hi, 0.0)
                for k, (lo, hi) in windows.items()}
        flags = [k for k in windows if d[k].in_domain is not True]
        ranked.append({"surface": surf, "score (eV)": round(max(gaps.values()), 4),
                       **{k: round(d[k].value_ev, 4) for k in windows},
                       "note": ("values outside or unassessed domain: " + ", ".join(flags))
                       if flags else ""})
    ranked.sort(key=lambda r: r["score (eV)"])
    return ranked + unranked


BUILTIN_TABLE = "oxide_descriptors_uma-s-1p2p1-oc22_v2.csv"
OC22_DFT_TABLE = "oc22_dft_surface_table.csv"


def _public(name: str) -> str:
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "data", "public", name))


def builtin_table_path() -> str:
    """The table computed in this project with a public model (data/public/)."""
    return _public(BUILTIN_TABLE)


def oc22_dft_table_path() -> str:
    """DFT values extracted from OC22 (pipelines/build_oc22_dft_table.py)."""
    return _public(OC22_DFT_TABLE)


def elements_of(formula: str) -> List[str]:
    """'In2O3' -> ['In', 'O']: element symbols in order of appearance."""
    import re
    out: List[str] = []
    for e in re.findall(r"[A-Z][a-z]?", formula):
        if e not in out:
            out.append(e)
    return out


TEMPLATE_CSV = (
    "material_id,formula,facet,termination,descriptor,value_eV,std_eV,origin,"
    "method,source,in_domain\n")
