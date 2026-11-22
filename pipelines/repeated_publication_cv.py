"""
How stable is the 'unseen publication' score of the literature models?

    python pipelines/repeated_publication_cv.py <out_dir>

WHY
    performance.evaluate and conversion_model.evaluate score the models on ONE
    partition of the publications into five folds (sklearn GroupKFold). That
    partition depends on the library version: with scikit-learn 1.7.2 / numpy
    1.26 the conversion model scored R2 = 0.22 on unseen publications, with
    scikit-learn 1.9.1 / numpy 2.4 it scored -0.05. One partition is one draw.

WHAT THIS DOES
    Repeats the by-publication evaluation over N_PARTITIONS random partitions,
    built here so they do not depend on scikit-learn: the sorted unique DOIs are
    permuted with numpy.random.default_rng(seed) and dealt round-robin into five
    folds. Models, encoders, hyperparameters and targets are exactly those of
    the two modules. For each partition and each of the three targets (yield,
    conversion, selectivity) it records, pooled over the five held-out folds:
    R2 and MAE of the training-median baseline, the ridge model and the forest;
    the 90% split-conformal half-width; and the coverage obtained when the
    quantile comes from the other folds.

FIXED BEFORE THE RUN (2026-11-22)
    * N_PARTITIONS = 50, seeds 0..49, five folds. No partition is dropped.
    * Reported: median, 5th and 95th percentile, minimum and maximum over the
      partitions. The number to quote is the median with the 5-95% range.
    * Decision rule for the app: a target is estimated in the app only if the
      forest has a lower MAE than the training-median baseline in at least 90%
      of the partitions. Otherwise the estimate is withheld, as selectivity is.
    * Interval to show: the 90% quantile of the absolute held-out residuals
      pooled over all partitions.

One JSON line per (target, seed) is appended to <out_dir>/partitions.jsonl; a
rerun skips what is already there. summary.json is rewritten from the lines.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from co2dash import conversion_model as cm                         # noqa: E402
from co2dash import performance as pf                              # noqa: E402

N_PARTITIONS = 50
N_FOLDS = 5
ALPHA = pf.ALPHA
MIN_WIN_SHARE = 0.90


def partition(dois: np.ndarray, seed: int, k: int = N_FOLDS):
    """[(train_idx, test_idx)] with whole publications held out together."""
    return pf.publication_folds(dois, seed, k)


def partition_digest(splits) -> str:
    h = hashlib.sha256()
    for _, te in splits:
        h.update(np.asarray(te, np.int64).tobytes())
    return h.hexdigest()[:16]


def _score(y, p):
    err = p - y
    return {"r2": float(1.0 - np.sum(err ** 2) / np.sum((y - y.mean()) ** 2)),
            "mae": float(np.mean(np.abs(err)))}


def tasks():
    """name -> (frame, y, dois, oof function, unit of the error)."""
    d = pf.load_dataset()
    out = {"yield": (d, np.log10(d["sty_mg_g_h"].to_numpy(float)), d["doi"].to_numpy(),
                     pf._oof, "log10(STY)")}
    c = cm.load_dataset()
    for t, col in cm.TARGETS.items():
        s = c[c[col].notna()].reset_index(drop=True)
        out[t] = (s, s[col].to_numpy(float), s["doi"].to_numpy(), cm._oof,
                  "percentage points")
    return out


def one(d, y, dois, oof, seed: int) -> dict:
    splits = partition(dois, seed)
    rec = {"seed": seed, "digest": partition_digest(splits),
           "test_rows": [int(len(te)) for _, te in splits]}
    for label, make in (("median", None), ("linear", pf._ridge), ("forest", pf._forest)):
        p = oof(d, y, splits, make)
        rec[label] = _score(y, p)
        if label == "forest":
            resid = np.abs(p - y)
    covered = np.zeros(len(y), bool)
    for tr, te in splits:
        covered[te] = resid[te] <= np.quantile(resid[tr], 1.0 - ALPHA)
    rec["half_width"] = float(np.quantile(resid, 1.0 - ALPHA))
    rec["coverage"] = float(covered.mean())
    rec["abs_resid"] = [round(float(x), 5) for x in resid]
    return rec


def _dist(v):
    v = np.asarray(v, float)
    return {"median": float(np.median(v)), "p05": float(np.quantile(v, 0.05)),
            "p95": float(np.quantile(v, 0.95)), "min": float(v.min()), "max": float(v.max())}


def summarise(lines) -> dict:
    import sklearn
    out = {"n_partitions": N_PARTITIONS, "n_folds": N_FOLDS, "nominal_coverage": 1 - ALPHA,
           "rule": f"estimate shown only if forest MAE < median-baseline MAE in at "
                   f"least {MIN_WIN_SHARE:.0%} of partitions",
           "environment": {"python": platform.python_version(), "numpy": np.__version__,
                           "scikit-learn": sklearn.__version__},
           "data_sha256": {"yield": pf.DATA_SHA256, "conversion_selectivity": cm.DATA_SHA256},
           "targets": {}}
    for t in sorted({r["target"] for r in lines}):
        rs = sorted((r for r in lines if r["target"] == t), key=lambda r: r["seed"])
        wins = [r["forest"]["mae"] < r["median"]["mae"] for r in rs]
        res = {"unit": rs[0]["unit"], "partitions_done": len(rs),
               "partition_digests": hashlib.sha256(
                   "".join(r["digest"] for r in rs).encode()).hexdigest()[:16],
               "forest_beats_median_share": float(np.mean(wins)),
               "forest_r2_positive_share": float(np.mean([r["forest"]["r2"] > 0 for r in rs])),
               "half_width_per_partition": _dist([r["half_width"] for r in rs]),
               "coverage": _dist([r["coverage"] for r in rs])}
        for m in ("median", "linear", "forest"):
            res[m] = {"r2": _dist([r[m]["r2"] for r in rs]),
                      "mae": _dist([r[m]["mae"] for r in rs])}
        res["mae_forest_minus_median"] = _dist(
            [r["forest"]["mae"] - r["median"]["mae"] for r in rs])
        res["half_width_pooled"] = float(np.quantile(
            np.concatenate([r["abs_resid"] for r in rs]), 1.0 - ALPHA))
        res["estimate_shown"] = bool(len(rs) == N_PARTITIONS
                                     and np.mean(wins) >= MIN_WIN_SHARE)
        out["targets"][t] = res
    return out


def main(out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "partitions.jsonl")
    lines = []
    if os.path.exists(path):
        with open(path) as fh:
            lines = [json.loads(ln) for ln in fh if ln.strip()]
    done = {(r["target"], r["seed"]) for r in lines}
    for name, (d, y, dois, oof, unit) in tasks().items():
        for seed in range(N_PARTITIONS):
            if (name, seed) in done:
                continue
            rec = one(d, y, dois, oof, seed)
            rec.update(target=name, unit=unit)
            with open(path, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            lines.append(rec)
            print(f"{name:11s} seed {seed:2d}  forest R2 {rec['forest']['r2']:+.3f} "
                  f"MAE {rec['forest']['mae']:.3f}  median MAE {rec['median']['mae']:.3f}  "
                  f"half-width {rec['half_width']:.3f}", flush=True)
    summary = summarise(lines)
    with open(os.path.join(out_dir, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    for t, v in summary["targets"].items():
        print(f"{t:11s} forest R2 {v['forest']['r2']['median']:+.3f} "
              f"[{v['forest']['r2']['p05']:+.3f}, {v['forest']['r2']['p95']:+.3f}]  "
              f"beats median baseline in {v['forest_beats_median_share']:.0%}  "
              f"shown: {v['estimate_shown']}")
    return summary


if __name__ == "__main__":
    main(sys.argv[1])
