"""
Build the adsorption benchmark set from OC22 IS2RE-total.

A pair is one adsorbate+slab system from a validation split and its clean slab,
both with a DFT-relaxed geometry and DFT total energy in the dataset. The
quantity compared later is

    dE = E(adsorbate+slab) - E(slab)          (eV, no gas-phase reference)

which differs from an adsorption energy only by a constant per adsorbate.

Selection (fixed before any model is run):
  * validation splits only (val_id: materials seen in training; val_ood: not);
  * exactly one adsorbate (nads == 1), of the kinds the descriptor layer uses;
  * the clean slab is in the dataset with a relaxed energy, and the atom counts
    differ by exactly the adsorbate's atoms;
  * at most N_PER pairs per (split, adsorbate), drawn with a fixed seed.

    python pipelines/build_oc22_benchmark.py data/external/oc22 results/oc22_benchmark
"""
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc22_io as io_                                              # noqa: E402

ADSORBATES = {"H": 1, "O": 1, "OH": 2, "CO": 2, "H2O": 3}   # metadata symbol -> atoms
N_PER, SEED = 40, 0


def main(root: str, out_dir: str) -> None:
    meta = io_.safe_load_file(os.path.join(root, "oc22_metadata.pkl"))
    cand, need_slab = [], set()
    for split in ("val_id", "val_ood"):
        for rec in io_.iter_records(root, split):
            m = meta.get(int(rec["sid"]))
            if not m or m.get("nads") != 1 or m.get("ads_symbols") not in ADSORBATES:
                continue
            if rec["y_relaxed"] is None or m.get("slab_sid") is None:
                continue
            cand.append({"sid": int(rec["sid"]), "slab_sid": int(m["slab_sid"]),
                         "split": split, "adsorbate": m["ads_symbols"],
                         "bulk_id": m["bulk_id"], "bulk_symbols": m["bulk_symbols"],
                         "miller_index": list(m["miller_index"]),
                         "natoms": int(rec["natoms"]), "e_dft": float(rec["y_relaxed"])})
            need_slab.add(int(m["slab_sid"]))
    slabs = {}
    for split in ("train", "val_id", "val_ood"):
        for rec in io_.iter_records(root, split):
            sid = int(rec["sid"])
            if sid in need_slab and rec["y_relaxed"] is not None:
                slabs[sid] = {"split": split, "natoms": int(rec["natoms"]),
                              "e_dft": float(rec["y_relaxed"])}
    ok = []
    for c in cand:
        s = slabs.get(c["slab_sid"])
        if s is None or c["natoms"] - s["natoms"] != ADSORBATES[c["adsorbate"]]:
            continue
        c.update(slab_split=s["split"], slab_e_dft=s["e_dft"],
                 de_dft=c["e_dft"] - s["e_dft"])
        ok.append(c)
    rng = random.Random(SEED)
    groups = collections.defaultdict(list)
    for c in sorted(ok, key=lambda c: c["sid"]):
        groups[(c["split"], c["adsorbate"])].append(c)
    chosen = []
    for key in sorted(groups):
        g = groups[key]
        chosen += rng.sample(g, min(N_PER, len(g)))
    os.makedirs(out_dir, exist_ok=True)
    out = {"source": "OC22 IS2RE-total, Tran et al., ACS Catal. 13, 3066 (2023), CC BY 4.0",
           "archive_md5": "b35dc24e99ef3aeaee6c5c949903de94",
           "selection": {"adsorbates": ADSORBATES, "n_per_group": N_PER, "seed": SEED},
           "counts": {"single-adsorbate candidates": len(cand),
                      "with usable clean slab": len(ok), "chosen": len(chosen),
                      "available per group": {f"{k[0]}/{k[1]}": len(v)
                                              for k, v in sorted(groups.items())}},
           "pairs": chosen}
    path = os.path.join(out_dir, "benchmark_set.json")
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out["counts"], indent=1))
    print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
