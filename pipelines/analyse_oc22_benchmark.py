"""
Compare model energies with DFT on the OC22 benchmark pairs.

    python pipelines/analyse_oc22_benchmark.py results/oc22_benchmark <model>

Reported, per split and adsorbate:
  dE           E(ads+slab) - E(slab), model against DFT, on DFT-relaxed geometries
  MAE          mean |dE_model - dE_DFT|
  offset       mean (dE_model - dE_DFT): a constant per adsorbate. For a model
               trained with other pseudopotentials or references it is expected
               to be non-zero and is harmless for ranking surfaces.
  MAE centred  MAE after removing that offset. This is the error that matters
               when surfaces are compared for ONE adsorbate.
  Spearman     rank correlation of dE_model with dE_DFT
Also the total-energy error per atom over all structures.

What this does NOT test: geometries relaxed by the model (these are DFT
geometries), oxygen-vacancy energies, and any oxide or facet outside OC22.
"""
import collections
import json
import os
import sys

import numpy as np


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if len(a) > 2 else float("nan")


def main(out_dir: str, model: str) -> dict:
    with open(os.path.join(out_dir, "benchmark_set.json")) as fh:
        bench = json.load(fh)
    e, errors = {}, 0
    with open(os.path.join(out_dir, f"energies_{model}.jsonl")) as fh:
        for ln in fh:
            r = json.loads(ln)
            if "e_model" in r:
                e[r["sid"]] = (r["e_model"], r["natoms"])
            else:
                errors += 1
    rows = []
    for p in bench["pairs"]:
        if p["sid"] in e and p["slab_sid"] in e:
            rows.append({**p, "de_model": e[p["sid"]][0] - e[p["slab_sid"]][0]})
    out = {"model": model, "pairs_evaluated": len(rows), "pairs_total": len(bench["pairs"]),
           "structures_failed": errors, "groups": {}}
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["split"], r["adsorbate"])].append(r)
        groups[(r["split"], "all")].append(r)
    for (split, ads), g in sorted(groups.items()):
        d = np.array([r["de_model"] - r["de_dft"] for r in g])
        ref = np.array([r["de_dft"] for r in g])
        mod = np.array([r["de_model"] for r in g])
        if ads == "all":          # centre per adsorbate, then pool
            cen = np.concatenate([
                (lambda x: x - x.mean())(np.array([r["de_model"] - r["de_dft"]
                                                   for r in g if r["adsorbate"] == a]))
                for a in sorted({r["adsorbate"] for r in g})])
        else:
            cen = d - d.mean()
        out["groups"][f"{split}/{ads}"] = {
            "n": len(g), "mae_eV": float(np.mean(np.abs(d))), "offset_eV": float(d.mean()),
            "mae_centred_eV": float(np.mean(np.abs(cen))),
            "rmse_centred_eV": float(np.sqrt(np.mean(cen ** 2))),
            "sd_dft_eV": float(ref.std()),
            "spearman": spearman(mod, ref) if ads != "all" else None}
    # total energy per atom, every structure with a DFT energy
    dft = {p["sid"]: p["e_dft"] for p in bench["pairs"]}
    dft.update({p["slab_sid"]: p["slab_e_dft"] for p in bench["pairs"]})
    per_atom = np.array([(e[s][0] - dft[s]) / e[s][1] for s in e if s in dft])
    out["total_energy_per_atom"] = {"n": int(len(per_atom)),
                                    "mae_eV": float(np.mean(np.abs(per_atom))),
                                    "mean_eV": float(per_atom.mean())}
    with open(os.path.join(out_dir, f"summary_{model}.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print(f"{model}: {len(rows)}/{len(bench['pairs'])} pairs, {errors} failed structures")
    print(f"total energy per atom: MAE {out['total_energy_per_atom']['mae_eV']:.3f} eV "
          f"(mean {out['total_energy_per_atom']['mean_eV']:+.3f})")
    print(f"{'group':16s} {'n':>4s} {'MAE':>7s} {'offset':>8s} {'MAE cen':>8s} "
          f"{'sd DFT':>7s} {'rho':>6s}")
    for k, v in out["groups"].items():
        rho = "" if v["spearman"] is None else f"{v['spearman']:.2f}"
        print(f"{k:16s} {v['n']:4d} {v['mae_eV']:7.3f} {v['offset_eV']:+8.3f} "
              f"{v['mae_centred_eV']:8.3f} {v['sd_dft_eV']:7.3f} {rho:>6s}")
    return out


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
