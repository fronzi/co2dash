"""
Extract a DFT descriptor table for thousands of oxide surfaces from OC22.

    python pipelines/build_oc22_dft_table.py data/external/oc22 <out_dir>

No calculation is run. Every number is a difference of two DFT total energies
already in the public OC22 IS2RE-total data (Tran et al., ACS Catal. 13, 3066
(2023), doi:10.1021/acscatal.2c05426; data CC BY 4.0; PBE+U as set by the
authors):

    dE_X = E(X + slab) - E(slab)          eV, same slab, no gas-phase reference

the definition used everywhere in co2dash (see descriptors.py). It is offset
from an adsorption energy by one constant per adsorbate X, so values compare
down one adsorbate, never across adsorbates.

RULES, fixed before the table was looked at
  * splits train, val_id, val_ood (test splits carry no energies);
  * systems with exactly one adsorbate, of the nine OC22 kinds;
  * the clean slab of the same slab id is in the data with an energy, and the
    adsorbate system has exactly the slab's atoms plus the adsorbate's (checked
    element by element);
  * a relaxed adsorbate is flagged and NOT used for the surface table if
      - desorbed: no adsorbate atom within 3.0 A of a slab atom (minimum-image);
      - dissociated: a multi-atom adsorbate whose atoms are no longer one
        connected group under ASE natural cutoffs x 1.25.
    Surface reconstruction and adsorbate migration are NOT checked.
  * surface table: one value per (clean slab, adsorbate) = the LOWEST dE over
    the unflagged sites OC22 sampled, with the number of sites and the spread
    written next to it. OC22 placed adsorbates by its own heuristics, so the
    lowest sampled site is not guaranteed to be the most stable one.

OUTPUT (out_dir)
  oc22_dft_pairs.csv     every pair, flagged or not, with sids: the full record
  oc22_dft_surface_table.csv   the descriptor table in the co2dash contract
  summary.json           counts at each step
"""
from __future__ import annotations

import collections
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc22_io as io_                                              # noqa: E402

ADSORBATES = {               # OC22 metadata symbol -> (descriptor name, composition)
    "H": ("dE_H", {"H": 1}), "O": ("dE_O", {"O": 1}), "C": ("dE_C", {"C": 1}),
    "N": ("dE_N", {"N": 1}), "OH": ("dE_OH", {"O": 1, "H": 1}),
    "HO2": ("dE_OOH", {"O": 2, "H": 1}), "H2O": ("dE_H2O", {"O": 1, "H": 2}),
    "CO": ("dE_CO", {"C": 1, "O": 1}), "O2": ("dE_O2", {"O": 2}),
}
DESORBED_A = 3.0
BOND_MULT = 1.25
SPLITS = ("train", "val_id", "val_ood")
SOURCE = ("OC22 IS2RE-total (Tran et al., ACS Catal. 13, 3066 (2023), "
          "doi:10.1021/acscatal.2c05426; CC BY 4.0)")


def _counts(numbers) -> collections.Counter:
    from ase.data import chemical_symbols
    return collections.Counter(chemical_symbols[int(z)] for z in numbers)


def geometry_flags(rec: dict, n_ads: int) -> list:
    """['desorbed'] / ['dissociated'] / [] for a relaxed adsorbate system. The
    adsorbate is the atoms with tag 2 (OC22 convention)."""
    from ase.neighborlist import NeighborList, natural_cutoffs
    a = io_.to_atoms(rec, relaxed=True)
    tags = np.asarray(rec["tags"]).astype(int)
    ads = np.where(tags == 2)[0]
    slab = np.where(tags != 2)[0]
    if len(ads) != n_ads:
        return [f"adsorbate atoms tagged {len(ads)}, expected {n_ads}"]
    flags = []
    d = a.get_distances(int(ads[0]), slab, mic=True)
    for i in ads[1:]:
        d = np.minimum(d, a.get_distances(int(i), slab, mic=True))
    if d.min() > DESORBED_A:
        flags.append("desorbed")
    if len(ads) > 1:
        sub = a[ads]
        nl = NeighborList([c * BOND_MULT for c in natural_cutoffs(sub)],
                          self_interaction=False, bothways=True)
        nl.update(sub)
        seen, todo = {0}, [0]
        while todo:
            j = todo.pop()
            for k in nl.get_neighbors(j)[0]:
                if k not in seen:
                    seen.add(k)
                    todo.append(k)
        if len(seen) != len(sub):
            flags.append("dissociated")
    return flags


def reduced_formula(bulk_symbols: str) -> str:
    from pymatgen.core import Composition
    return Composition(bulk_symbols).reduced_formula


def main(root: str, out_dir: str) -> dict:
    meta = io_.safe_load_file(os.path.join(root, "oc22_metadata.pkl"))
    os.makedirs(out_dir, exist_ok=True)
    cand, slabs, n_seen = [], {}, collections.Counter()
    for split in SPLITS:
        for rec in io_.iter_records(root, split):
            sid = int(rec["sid"])
            m = meta.get(sid)
            n_seen["records"] += 1
            if not m or rec["y_relaxed"] is None:
                n_seen["no metadata or no energy"] += 1
                continue
            if m.get("nads") == 0:
                slabs[sid] = {"split": split, "e": float(rec["y_relaxed"]),
                              "counts": _counts(rec["atomic_numbers"])}
            elif m.get("nads") == 1 and m.get("ads_symbols") in ADSORBATES \
                    and m.get("slab_sid") is not None:
                cand.append((split, sid, m, rec))
    n_seen["single-adsorbate systems of the nine kinds"] = len(cand)

    pairs = []
    for split, sid, m, rec in cand:
        name, comp = ADSORBATES[m["ads_symbols"]]
        s = slabs.get(int(m["slab_sid"]))
        row = {"sid": sid, "slab_sid": int(m["slab_sid"]), "split": split,
               "bulk_id": m["bulk_id"], "bulk_symbols": m["bulk_symbols"],
               "miller_index": "".join(f"({' '.join(str(int(x)) for x in m['miller_index'])})"),
               "adsorbate": m["ads_symbols"], "descriptor": name,
               "e_ads_slab_eV": float(rec["y_relaxed"]), "e_slab_eV": None,
               "dE_eV": None, "flags": ""}
        if s is None:
            row["flags"] = "clean slab not in the data"
        else:
            diff = _counts(rec["atomic_numbers"])
            diff.subtract(s["counts"])
            diff = {k: v for k, v in diff.items() if v}
            if diff != comp:
                row["flags"] = f"atoms differ from slab + adsorbate: {diff}"
            else:
                row["e_slab_eV"] = s["e"]
                row["dE_eV"] = row["e_ads_slab_eV"] - s["e"]
                row["flags"] = ";".join(geometry_flags(rec, sum(comp.values())))
        pairs.append(row)

    pairs.sort(key=lambda r: r["sid"])
    with open(os.path.join(out_dir, "oc22_dft_pairs.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(pairs[0]))
        w.writeheader()
        w.writerows(pairs)

    groups = collections.defaultdict(list)
    for r in pairs:
        if r["dE_eV"] is not None and not r["flags"]:
            groups[(r["slab_sid"], r["descriptor"])].append(r)
    formula_cache = {}
    out = []
    for (slab_sid, desc), rs in sorted(groups.items()):
        r0 = rs[0]
        f = formula_cache.setdefault(r0["bulk_symbols"], reduced_formula(r0["bulk_symbols"]))
        v = [r["dE_eV"] for r in rs]
        best = min(rs, key=lambda r: r["dE_eV"])
        hyp = "" if r0["bulk_id"].startswith("mp-") else "; hypothetical bulk (not a Materials Project entry)"
        out.append({
            "material_id": r0["bulk_id"], "formula": f, "facet": r0["miller_index"],
            "termination": f"OC22 slab {slab_sid}", "descriptor": desc,
            "value_eV": f"{best['dE_eV']:.4f}", "std_eV": "", "origin": "DFT",
            "method": (f"PBE+U (OC22); dE = E(ads+slab) - E(slab), no gas reference; "
                       f"lowest of {len(v)} sampled site(s)"
                       + (f", spread {max(v) - min(v):.2f} eV" if len(v) > 1 else "") + hyp),
            "source": f"{SOURCE}; sid {best['sid']}",
            "in_domain": ""})
    with open(os.path.join(out_dir, "oc22_dft_surface_table.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)

    flags = collections.Counter(r["flags"].split(":")[0] or "ok" for r in pairs)
    summary = {
        "source": SOURCE, "rules": {"desorbed_above_A": DESORBED_A,
                                    "bond_cutoff_multiplier": BOND_MULT,
                                    "surface_value": "lowest dE over unflagged sampled sites"},
        "counts": {**n_seen, "pairs by flag": dict(flags),
                   "surface-descriptor values": len(out),
                   "surfaces (clean slabs)": len({r["termination"] for r in out}),
                   "bulk materials": len({r["material_id"] for r in out}),
                   "reduced formulas": len({r["formula"] for r in out}),
                   "values by descriptor": dict(collections.Counter(r["descriptor"] for r in out)),
                   "hypothetical bulks": len({r["material_id"] for r in out
                                              if not r["material_id"].startswith("mp-")})}}
    with open(os.path.join(out_dir, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary["counts"], indent=1))
    return summary


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
