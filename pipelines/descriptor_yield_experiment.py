"""
Do surface descriptors improve the literature yield model?

    python pipelines/descriptor_yield_experiment.py results/oxide_descriptors/<run> <out.json>

Implements, without change, the two tests fixed in
results/oxide_descriptor_experiment_PREREGISTRATION_2026-11-21.md.

Descriptor of an oxide = the lowest value over the sites tried, counting only
relaxations that converged and, for adsorbates, stayed bound. An oxide with no
such value for a descriptor has it missing (flagged), never filled in.

Slots described per measurement: support 1, support 2, and the active oxide(s)
of the In2O3 family (In2O3) and of the ZnO-ZrO2 family (ZnO and ZrO2).
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from co2dash import performance as pf                              # noqa: E402

DESCRIPTORS = ("dE_H", "dE_OH", "dE_CO", "dE_vacO")
OXIDES = ("ZnO", "ZrO2", "Al2O3", "CeO2", "SiO2", "TiO2", "Ga2O3", "In2O3", "Fe3O4")
ACTIVE = {"In2O3": ("In2O3", None), "ZnO-ZrO2": ("ZnO", "ZrO2")}


def load_descriptors(run_dir: str) -> dict:
    out = {}
    for path in sorted(glob.glob(os.path.join(run_dir, "*.jsonl"))):
        oxide = os.path.basename(path)[:-6]
        vals = {}
        with open(path) as fh:
            for ln in fh:
                r = json.loads(ln)
                d = r.get("descriptor")
                if d and r.get("converged") and r.get("bound", True):
                    vals[d] = min(vals.get(d, np.inf), r["value_eV"])
        out[oxide] = vals
    return out


def descriptor_columns(d, desc: dict):
    """(matrix, names). One block of len(DESCRIPTORS)+1 columns per slot: the
    values (0 where missing) and a 'described' flag."""
    slots = {"support1": d["support1"].to_numpy(), "support2": d["support2"].to_numpy(),
             "active1": np.array([ACTIVE.get(f, (None, None))[0] for f in d["family"]], object),
             "active2": np.array([ACTIVE.get(f, (None, None))[1] for f in d["family"]], object)}
    cols, names = [], []
    for slot, ox in slots.items():
        for k in DESCRIPTORS:
            cols.append(np.array([desc.get(o, {}).get(k, np.nan) if o else np.nan
                                  for o in ox], float))
            names.append(f"{slot}:{k}")
    X = np.column_stack(cols)
    flags = (~np.isnan(X)).astype(float)
    return np.column_stack([np.nan_to_num(X, nan=0.0), flags]), names + [n + ":known" for n in names]


def contains(d, oxide: str) -> np.ndarray:
    m = (d["support1"] == oxide) | (d["support2"] == oxide) | (d["support3"] == oxide)
    for fam, pair in ACTIVE.items():
        if oxide in pair:
            m |= d["family"] == fam
    return m.to_numpy()


def _fit_predict(Xtr, ytr, Xte):
    return pf._forest().fit(Xtr, ytr).predict(Xte)


def _scores(y, p):
    return {"r2": float(1 - np.sum((p - y) ** 2) / np.sum((y - y.mean()) ** 2)),
            "mae": float(np.mean(np.abs(p - y))), "n": int(len(y))}


def main(run_dir: str, out_path: str) -> dict:
    from sklearn.model_selection import GroupKFold
    d = pf.load_dataset()
    y = np.log10(d["sty_mg_g_h"].to_numpy(float))
    desc = load_descriptors(run_dir)
    D, dnames = descriptor_columns(d, desc)
    res = {"run": run_dir, "descriptors": desc,
           "oxides_described": sorted(o for o in desc if desc[o]),
           "rows_with_any_descriptor": int((D[:, len(dnames) // 2:].sum(1) > 0).sum())}

    # ---- primary: unseen publication, baseline vs baseline + descriptors
    folds = list(GroupKFold(5).split(d, y, d["doi"].to_numpy()))
    per_fold = []
    for tr, te in folds:
        enc = pf.Encoder.fit(d.iloc[tr])
        Btr, Bte = enc.transform(d.iloc[tr]), enc.transform(d.iloc[te])
        pb = _fit_predict(Btr, y[tr], Bte)
        pd_ = _fit_predict(np.column_stack([Btr, D[tr]]), y[tr], np.column_stack([Bte, D[te]]))
        per_fold.append({"baseline": _scores(y[te], pb), "with_descriptors": _scores(y[te], pd_)})
    dr2 = [f["with_descriptors"]["r2"] - f["baseline"]["r2"] for f in per_fold]
    dmae = [f["with_descriptors"]["mae"] - f["baseline"]["mae"] for f in per_fold]
    mean = lambda k, m: float(np.mean([f[k][m] for f in per_fold]))   # noqa: E731
    prim = {"per_fold": per_fold,
            "r2_baseline": mean("baseline", "r2"), "r2_with": mean("with_descriptors", "r2"),
            "mae_baseline": mean("baseline", "mae"), "mae_with": mean("with_descriptors", "mae"),
            "delta_r2_per_fold": dr2, "delta_mae_per_fold": dmae,
            "folds_r2_up": int(sum(x > 0 for x in dr2))}
    prim["success"] = bool(prim["r2_with"] - prim["r2_baseline"] >= 0.05
                           and prim["mae_with"] < prim["mae_baseline"]
                           and prim["folds_r2_up"] >= 4)
    res["primary_unseen_publication"] = prim

    # ---- secondary: unseen oxide; A = descriptors without oxide identity, B = baseline
    sec, wins = {}, 0
    for ox in OXIDES:
        te = contains(d, ox)
        tr = ~te
        if te.sum() < 5 or not desc.get(ox):
            sec[ox] = {"skipped": "fewer than 5 rows" if te.sum() < 5 else "no descriptor values"}
            continue
        enc = pf.Encoder.fit(d[tr])
        Btr, Bte = enc.transform(d[tr]), enc.transform(d[te])
        keep = [i for i, n in enumerate(enc.names)
                if not n.startswith(("support1=", "support2="))]
        pa = _fit_predict(np.column_stack([Btr[:, keep], D[tr]]), y[tr],
                          np.column_stack([Bte[:, keep], D[te]]))
        pb = _fit_predict(Btr, y[tr], Bte)
        a, b = _scores(y[te], pa), _scores(y[te], pb)
        sec[ox] = {"A_descriptors_no_identity": a, "B_baseline": b,
                   "A_better": bool(a["mae"] < b["mae"])}
        wins += a["mae"] < b["mae"]
    tested = [o for o in sec if "skipped" not in sec[o]]
    res["secondary_unseen_oxide"] = {"per_oxide": sec, "A_wins": int(wins),
                                     "oxides_tested": len(tested),
                                     "success": bool(wins >= 6)}
    with open(out_path, "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    p = res["primary_unseen_publication"]
    print(f"primary: R2 {p['r2_baseline']:.3f} -> {p['r2_with']:.3f}, "
          f"MAE {p['mae_baseline']:.3f} -> {p['mae_with']:.3f}, "
          f"folds up {p['folds_r2_up']}/5, success={p['success']}")
    for ox, v in sec.items():
        if "skipped" in v:
            print(f"  {ox:6s} skipped: {v['skipped']}")
        else:
            print(f"  {ox:6s} n={v['B_baseline']['n']:4d}  MAE A {v['A_descriptors_no_identity']['mae']:.3f}"
                  f"  B {v['B_baseline']['mae']:.3f}  A better: {v['A_better']}")
    print(f"secondary: A wins {wins}/{len(tested)}, success={res['secondary_unseen_oxide']['success']}")
    return res


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
