"""
Catalyst description + operating conditions -> CO2 conversion and methanol
selectivity, from a second public collection of measurements.

    A. Toldy, O. Krejci, A. Santasalo-Aarnio, P. Rinke, P. Pisal, "TheMeCat:
    Dataset of Thermocatalytic Conversion of CO2 to Methanol", Sci. Data (2025),
    doi:10.1038/s41597-025-06482-8. Data: Zenodo, doi:10.5281/zenodo.17085762,
    version 1.0, CC BY 4.0. 821 measurements from 52 publications (the file has
    1124 lines; 303 are empty).

WHY A SECOND MODEL
    performance.py predicts the space-time yield, the only target its dataset
    has. The economics need the per-pass CO2 conversion and the selectivity,
    which TheMeCat reports directly.

STATUS (2026-11-22)
    Over 50 partitions of the publications the conversion model beats the
    training median in 76% of them (R2 0.09, 5-95% range -0.17 to 0.25) and the
    selectivity model in 94% (R2 0.03, 90% interval +-52 points). The app
    offers neither estimate. The earlier single-partition figure for conversion
    (R2 0.22) was one favourable draw. See docs/PERFORMANCE_MODEL.md.

EVALUATED EXACTLY LIKE performance.py
    Same forest and fixed hyperparameters, same baselines (training median;
    ridge), same three ways of holding data out (random; by publication; by
    catalyst family = `active_comp_1`), same split-conformal interval on
    by-publication residuals. Choices fixed before any held-out score was seen:
      * targets in PERCENTAGE POINTS, untransformed, for both quantities. No row
        is dropped for being zero; errors read directly as points.
      * rows without the target are left out of that target's model only.
      * missing numeric features are set to -1 with a 'known' flag; no value is
        imputed from other rows.
    The number to quote for a new catalyst is the by-publication one.

LIMITS
    As for performance.py: published data favour catalysts that worked;
    laboratory reactors are not plant loops; a recipe hides preparation
    details. Conversion depends strongly on space velocity, which 109 rows do
    not report. Nothing checks a prediction against thermodynamic equilibrium.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from .performance import ALPHA, RARE_LEVEL, SEED, _forest, _ridge, publication_folds

# 90% quantile of |held-out residual| pooled over 50 publication partitions, in
# percentage points (results/repeated_publication_cv_2026-11-22/; the two
# environments tried gave 11.16 and 11.19, 51.83 and 51.84; the larger is kept).
# Valid for the published data file only.
HALF_WIDTH_POINTS = {"conversion": 11.19, "selectivity": 51.84}

DATA_SOURCE = ("Toldy, Krejci, Santasalo-Aarnio, Rinke & Pisal, TheMeCat, Sci. Data "
               "(2025), doi:10.1038/s41597-025-06482-8; data "
               "doi:10.5281/zenodo.17085762 v1.0, CC BY 4.0")
DATA_SHA256 = "46000f00323ac64a79f63777e54c05634e83d1a6476176c8b6569122bd03dfbd"
DATA_FILE = "TheMeCat_v1.csv"

TARGETS = {"conversion": "CO2_conversion", "selectivity": "selectivity_CH3OH"}
NUMERIC = ("active_1_percent", "active_2_percent", "support_1_percent",
           "support_2_percent", "catalyst_surface_area_m2_g", "temperature_k",
           "pressure_bar", "pH2_pCO2_ratio", "GHSV_nlph_gcat")
CATEGORICAL = ("active_comp_1", "active_comp_2", "support_comp_1", "support_comp_2")
LOG_FEATURES = ("GHSV_nlph_gcat", "catalyst_surface_area_m2_g", "pressure_bar")
REQUIRED_INPUT = ("temperature_k", "pressure_bar", "pH2_pCO2_ratio")


def default_data_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "data", "public", DATA_FILE))


def load_dataset(path: Optional[str] = None, check_hash: bool = True):
    """The non-empty rows, categories stripped, missing categories as 'none'."""
    import pandas as pd
    path = path or default_data_path()
    with open(path, "rb") as fh:
        raw = fh.read()
    if check_hash and hashlib.sha256(raw).hexdigest() != DATA_SHA256:
        raise ValueError(f"{path} is not the file from doi:10.5281/zenodo.17085762 "
                         f"(sha256 differs). Pass check_hash=False to use it anyway.")
    d = pd.read_csv(path).dropna(how="all").reset_index(drop=True)
    for c in CATEGORICAL:
        d[c] = d[c].astype(object).where(d[c].notna(), "none").astype(str).str.strip()
    d["doi"] = d["doi_link"].astype(str).str.strip().str.lower()
    return d


@dataclass
class Encoder:
    levels: Dict[str, List[str]]
    ranges: Dict[str, Tuple[float, float]]
    names: List[str] = field(default_factory=list)

    @classmethod
    def fit(cls, d) -> "Encoder":
        levels = {}
        for c in CATEGORICAL:
            vc = d[c].value_counts()
            levels[c] = sorted(vc[vc >= RARE_LEVEL].index)
        ranges = {c: (float(d[c].min()), float(d[c].max())) for c in NUMERIC}
        enc = cls(levels, ranges)
        n = []
        for c in NUMERIC:
            n += [f"log10_{c}" if c in LOG_FEATURES else c, f"{c}:known"]
        n.append("inv_temperature")
        for c in CATEGORICAL:
            n += [f"{c}={lv}" for lv in levels[c]] + [f"{c}=other"]
        enc.names = n
        return enc

    def transform(self, d) -> np.ndarray:
        cols = []
        for c in NUMERIC:
            v = d[c].to_numpy(float)
            known = ~np.isnan(v)
            x = np.where(known, v, 1.0)
            x = np.log10(np.maximum(x, 1e-9)) if c in LOG_FEATURES else x
            cols += [np.where(known, x, -1.0), known.astype(float)]
        cols.append(1000.0 / d["temperature_k"].to_numpy(float))
        for c in CATEGORICAL:
            v = d[c].astype(str).to_numpy()
            seen = np.zeros(len(v), bool)
            for lv in self.levels[c]:
                hit = v == lv
                seen |= hit
                cols.append(hit.astype(float))
            cols.append((~seen).astype(float))
        return np.column_stack(cols)

    def applicability(self, row: dict) -> List[str]:
        out = []
        for c in NUMERIC:
            v = row.get(c)
            if v is None or (isinstance(v, float) and np.isnan(v)):
                continue
            lo, hi = self.ranges[c]
            if not lo <= float(v) <= hi:
                out.append(f"{c} = {v:g} is outside the training range {lo:g} to {hi:g}")
        for c in CATEGORICAL:
            if str(row.get(c, "none")) not in self.levels[c]:
                out.append(f"{c} = {row.get(c)!r} has fewer than {RARE_LEVEL} "
                           f"measurements in the data (treated as 'other')")
        return out


def _metrics(y, p) -> Dict[str, float]:
    err = p - y
    return {"n": int(len(y)),
            "r2": float(1.0 - np.sum(err ** 2) / np.sum((y - y.mean()) ** 2)),
            "mae_points": float(np.mean(np.abs(err))),
            "median_abs_points": float(np.median(np.abs(err))),
            "within_5_points": float(np.mean(np.abs(err) <= 5.0)),
            "bias_points": float(np.mean(err))}


def _oof(d, y, splits, make) -> np.ndarray:
    pred = np.full(len(y), np.nan)
    for tr, te in splits:
        if make is None:
            pred[te] = np.median(y[tr])
            continue
        enc = Encoder.fit(d.iloc[tr])
        pred[te] = make().fit(enc.transform(d.iloc[tr]), y[tr]).predict(
            enc.transform(d.iloc[te]))
    return pred


def evaluate(target: str, d=None, n_splits: int = 5) -> dict:
    """Held-out performance for 'conversion' or 'selectivity', in percentage
    points, under the three split schemes; plus interval coverage on held-out
    publications."""
    from sklearn.model_selection import KFold, LeaveOneGroupOut
    d = load_dataset() if d is None else d
    col = TARGETS[target]
    d = d[d[col].notna()].reset_index(drop=True)
    y = d[col].to_numpy(float)
    fam = d["active_comp_1"].to_numpy()
    schemes = {
        "random": list(KFold(n_splits, shuffle=True, random_state=SEED).split(d)),
        "by_publication": publication_folds(d["doi"].to_numpy(), SEED, n_splits),
        "by_family": list(LeaveOneGroupOut().split(d, y, fam)),
    }
    out = {"target": f"{col} (percentage points, untransformed)",
           "data": {"rows": int(len(d)), "publications": int(d["doi"].nunique()),
                    "families": {k: int(v) for k, v in d["active_comp_1"].value_counts().items()},
                    "source": DATA_SOURCE, "sha256": DATA_SHA256,
                    "target_median": float(np.median(y)), "target_sd": float(y.std())},
           "seed": SEED,
           "model": "RandomForestRegressor(n_estimators=300, min_samples_leaf=2); "
                    "hyperparameters fixed in advance, not tuned",
           "schemes": {}}
    oof_pub = None
    for name, splits in schemes.items():
        res = {}
        for label, make in (("median", None), ("linear", _ridge), ("forest", _forest)):
            p = _oof(d, y, splits, make)
            res[label] = _metrics(y, p)
            if label == "forest":
                keep = p
                if name == "by_publication":
                    oof_pub = p
        if name == "by_family":
            res["forest_per_family"] = {
                f: _metrics(y[fam == f], keep[fam == f])
                for f in sorted(set(fam)) if (fam == f).sum() >= 30}
        out["schemes"][name] = res
    resid = np.abs(oof_pub - y)
    covered = np.zeros(len(y), bool)
    for tr, te in schemes["by_publication"]:
        covered[te] = resid[te] <= np.quantile(resid[tr], 1.0 - ALPHA)
    out["interval"] = {"nominal": 1.0 - ALPHA,
                       "coverage_held_out": float(covered.mean()),
                       "half_width_points": float(np.quantile(resid, 1.0 - ALPHA))}
    return out


@dataclass
class Model:
    target: str
    encoder: Encoder
    forest: object
    half_width_points: float
    n_train: int
    source: str = DATA_SOURCE

    def predict(self, row: dict) -> Dict[str, object]:
        """Prediction for one catalyst and condition, in percent, clipped to
        0-100. Numeric inputs may be missing (None/NaN) except temperature,
        pressure and H2/CO2."""
        import pandas as pd
        missing = [c for c in REQUIRED_INPUT if row.get(c) is None]
        if missing:
            raise KeyError(f"missing input(s): {', '.join(missing)}")
        full = {**{c: np.nan for c in NUMERIC}, **{c: "none" for c in CATEGORICAL}, **row}
        v = float(self.forest.predict(self.encoder.transform(pd.DataFrame([full])))[0])
        return {"value": float(np.clip(v, 0, 100)),
                "lo": float(np.clip(v - self.half_width_points, 0, 100)),
                "hi": float(np.clip(v + self.half_width_points, 0, 100)),
                "interval": f"{1 - ALPHA:.0%} split-conformal, held-out publications",
                "outside_training": self.encoder.applicability(full)}


def fit(target: str, d=None) -> Model:
    """Train on all rows with the target. The interval is the recorded
    HALF_WIDTH_POINTS (50 publication partitions of the published file)."""
    d = load_dataset() if d is None else d
    d = d[d[TARGETS[target]].notna()].reset_index(drop=True)
    y = d[TARGETS[target]].to_numpy(float)
    q = HALF_WIDTH_POINTS[target]
    enc = Encoder.fit(d)
    return Model(target, enc, _forest().fit(enc.transform(d), y), q, int(len(d)))
