"""
Catalyst description + operating conditions -> methanol space-time yield.

An empirical model trained on a public collection of measured catalysts:

    M. Suvarna, T. P. Araujo, J. Perez-Ramirez, "A generalized machine learning
    framework to predict the space-time yield of methanol from thermocatalytic
    CO2 hydrogenation", Appl. Catal. B 315, 121530 (2022).
    Data: Zenodo, doi:10.5281/zenodo.6541445, CC BY 4.0, 1234 measurements from
    109 publications (Cu, In2O3, Pd and ZnO-ZrO2 catalyst families).

WHAT IT IS
    A regression of log10(STY) on what a paper reports about a catalyst (family,
    loading, supports, promoters, calcination, surface area) and about the test
    (temperature, pressure, space velocity, H2/CO2). It interpolates published
    measurements. It contains no chemistry and no surface descriptor.

HOW IT IS JUDGED (evaluate())
    Three ways of holding data out, because they answer different questions:
      random        another measurement from papers already seen  (optimistic)
      by publication  a catalyst from a paper the model has not seen
      by family     a catalyst family the model has not seen at all
    against two baselines (the training median; a linear model). Hyperparameters
    are fixed in advance and never tuned on the held-out data.

    The number to quote for a NEW catalyst is the by-publication one. The random
    split is reported only to show how much it flatters the model: measurements
    from one paper share a rig, a protocol and often a catalyst series.

PREDICTION INTERVALS
    Split-conformal on out-of-fold residuals of the by-publication split: the
    interval is +/- q in log10 units, q the 90th percentile of |residual| on
    publications the model did not see. Its coverage is checked on held-out
    publications (evaluate()['interval']). It is one width for every input: it
    does not know that some predictions are harder than others.

FROM STY TO CONVERSION
    carbon_per_pass() turns STY into the fraction of fed CO2 that leaves as
    methanol in one pass:
        x = STY * V_m / (GHSV * y_CO2 * M),   y_CO2 = 1 / (1 + H2/CO2)
    assuming the feed is only H2 and CO2 (no inert) and GHSV is at 273.15 K and
    101325 Pa. Neither is stated in the dataset. Three of the 1234 rows give
    x > 1 under these assumptions, so they do not hold everywhere.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

DATA_SOURCE = ("Suvarna, Araujo & Perez-Ramirez, Appl. Catal. B 315, 121530 (2022); "
               "data doi:10.5281/zenodo.6541445, CC BY 4.0")
DATA_SHA256 = "c7cc01236953af18cdabebaf5ccf24efb3b59e940962fc4707ac221c62f99cb9"
DATA_FILE = "suvarna2022_methanol_sty.xlsx"

M_MEOH_G = 32.04                                   # g/mol
V_M_CM3 = 8.314462618 * 273.15 / 101325.0 * 1e6    # cm3/mol at 273.15 K, 101325 Pa

# dataset column -> name used here
_COLS = {
    "STY [mgMeOH h-1 gcat-1]": "sty_mg_g_h", "Family": "family",
    "Metal Loading [wt.%]": "metal_loading_wt", "Support 1": "support1",
    "Name of Support2": "support2", "Name of Support 3": "support3",
    "Promoter 1": "promoter1", "Promoter 1 loading [wt.%]": "promoter1_loading_wt",
    "Promoter 2": "promoter2", "Promoter 2 loading [wt.%]": "promoter2_loading_wt",
    "Calcination Temperature [K]": "calcination_k",
    "Calcination duration [h]": "calcination_h", "SBET [m2 g-1]": "sbet_m2_g",
    "H2/CO2 [-]": "h2_co2", "GHSV [cm3 h-1 gcat-1]": "ghsv_cm3_g_h",
    "Pressure [Mpa]": "pressure_mpa", "Temperature [K]": "temperature_k",
    "Reference DOI": "doi",
}
NUMERIC = ("metal_loading_wt", "promoter1_loading_wt", "promoter2_loading_wt",
           "calcination_k", "calcination_h", "sbet_m2_g", "h2_co2", "ghsv_cm3_g_h",
           "pressure_mpa", "temperature_k")
CATEGORICAL = ("family", "support1", "support2", "promoter1")
LOG_FEATURES = ("ghsv_cm3_g_h", "sbet_m2_g", "pressure_mpa")
RARE_LEVEL = 5            # category levels with fewer rows are pooled as 'other'
ALPHA = 0.10              # 1 - nominal coverage of the interval
SEED = 0


def default_data_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "data", "public", DATA_FILE))


def load_dataset(path: Optional[str] = None, check_hash: bool = True):
    """The curated sheet as a DataFrame with the names in `_COLS`, plus the
    derived `x_per_pass`. Raises if the file is not the one this was written
    for (sha256), so a silently edited copy cannot be trained on."""
    import pandas as pd
    path = path or default_data_path()
    with open(path, "rb") as fh:
        raw = fh.read()
    if check_hash and hashlib.sha256(raw).hexdigest() != DATA_SHA256:
        raise ValueError(f"{path} is not the file from doi:10.5281/zenodo.6541445 "
                         f"(sha256 differs). Pass check_hash=False to use it anyway.")
    d = pd.read_excel(path, sheet_name="Curated Data")
    d.columns = [c.strip() for c in d.columns]
    d = d[list(_COLS)].rename(columns=_COLS)
    for c in CATEGORICAL + ("support3", "promoter2", "doi"):
        d[c] = d[c].astype(str).str.strip().replace({"0": "none"})
    d["doi"] = d["doi"].str.replace("DOI:", "", regex=False).str.strip().str.lower()
    d["x_per_pass"] = carbon_per_pass(d["sty_mg_g_h"], d["ghsv_cm3_g_h"], d["h2_co2"])
    return d


def carbon_per_pass(sty_mg_g_h, ghsv_cm3_g_h, h2_co2):
    """Fraction of the fed CO2 leaving as methanol in one pass. See the module
    docstring for the two assumptions (no inert; GHSV at 273.15 K, 1 atm)."""
    y_co2 = 1.0 / (1.0 + np.asarray(h2_co2, float))
    return (np.asarray(sty_mg_g_h, float) * 1e-3 * V_M_CM3
            / (np.asarray(ghsv_cm3_g_h, float) * y_co2 * M_MEOH_G))


# ------------------------------------------------------------------ features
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
        enc.names = enc._names()
        return enc

    def _names(self) -> List[str]:
        n = [f"log10_{c}" if c in LOG_FEATURES else c for c in NUMERIC] + ["inv_temperature"]
        for c in CATEGORICAL:
            n += [f"{c}={lv}" for lv in self.levels[c]] + [f"{c}=other"]
        return n

    def transform(self, d) -> np.ndarray:
        cols = []
        for c in NUMERIC:
            v = d[c].to_numpy(float)
            cols.append(np.log10(np.maximum(v, 1e-9)) if c in LOG_FEATURES else v)
        cols.append(1000.0 / d["temperature_k"].to_numpy(float))
        for c in CATEGORICAL:
            v = d[c].astype(str).to_numpy()
            known = np.zeros(len(v), bool)
            for lv in self.levels[c]:
                hit = v == lv
                known |= hit
                cols.append(hit.astype(float))
            cols.append((~known).astype(float))
        return np.column_stack(cols)

    def applicability(self, row: dict) -> List[str]:
        """Reasons this input lies outside what the model was trained on."""
        out = []
        for c in NUMERIC:
            lo, hi = self.ranges[c]
            if not lo <= float(row[c]) <= hi:
                out.append(f"{c} = {row[c]:g} is outside the training range "
                           f"{lo:g} to {hi:g}")
        for c in CATEGORICAL:
            if str(row[c]) not in self.levels[c]:
                out.append(f"{c} = {row[c]!r} has fewer than {RARE_LEVEL} "
                           f"measurements in the data (treated as 'other')")
        return out


def _forest():
    from sklearn.ensemble import RandomForestRegressor
    return RandomForestRegressor(n_estimators=300, min_samples_leaf=2,
                                 random_state=SEED, n_jobs=-1)


def _ridge():
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), Ridge(alpha=1.0))


# ---------------------------------------------------------------- evaluation
def publication_folds(dois, seed: int = SEED, k: int = 5):
    """[(train_idx, test_idx)] holding whole publications out together.

    The sorted unique DOIs are permuted with numpy's default_rng(seed) and dealt
    round-robin into k folds. Written here, not taken from scikit-learn's
    GroupKFold, because GroupKFold's assignment changed between library
    versions and the by-publication score depends on it (see
    pipelines/repeated_publication_cv.py). Folds hold equal numbers of
    publications, not of rows.
    """
    dois = np.asarray(dois)
    uniq = np.array(sorted(set(dois)))
    perm = np.random.default_rng(seed).permutation(len(uniq))
    fold_of = {uniq[j]: i % k for i, j in enumerate(perm)}
    f = np.array([fold_of[x] for x in dois])
    return [(np.where(f != i)[0], np.where(f == i)[0]) for i in range(k)]


# 90% quantile of |held-out residual| pooled over 50 publication partitions
# (results/repeated_publication_cv_2026-11-22/; 0.8614 and 0.8609 in the two
# environments tried, rounded up). Valid for the published data file only.
HALF_WIDTH_LOG10 = 0.862


def _metrics(y, p) -> Dict[str, float]:
    err = p - y
    ss_res, ss_tot = float(np.sum(err ** 2)), float(np.sum((y - y.mean()) ** 2))
    return {"n": int(len(y)), "r2": 1.0 - ss_res / ss_tot,
            "mae_log10": float(np.mean(np.abs(err))),
            "median_factor": float(10 ** np.median(np.abs(err))),
            "within_factor_2": float(np.mean(np.abs(err) <= np.log10(2.0))),
            "bias_log10": float(np.mean(err))}


def _oof(d, y, splits, make) -> np.ndarray:
    """Out-of-fold predictions; the encoder is fitted on each training fold."""
    pred = np.full(len(y), np.nan)
    for tr, te in splits:
        enc = Encoder.fit(d.iloc[tr])
        if make is None:                                   # median baseline
            pred[te] = np.median(y[tr])
        else:
            m = make().fit(enc.transform(d.iloc[tr]), y[tr])
            pred[te] = m.predict(enc.transform(d.iloc[te]))
    return pred


def evaluate(d=None, n_splits: int = 5) -> dict:
    """Held-out performance under the three split schemes, for the median
    baseline, the linear model and the forest; plus the interval coverage on
    held-out publications. Everything is in log10(STY / mg g-1 h-1)."""
    from sklearn.model_selection import KFold, LeaveOneGroupOut
    d = load_dataset() if d is None else d
    y = np.log10(d["sty_mg_g_h"].to_numpy(float))
    groups = d["doi"].to_numpy()
    schemes = {
        "random": list(KFold(n_splits, shuffle=True, random_state=SEED).split(d)),
        "by_publication": publication_folds(groups, SEED, n_splits),
        "by_family": list(LeaveOneGroupOut().split(d, y, d["family"].to_numpy())),
    }
    out = {"data": {"rows": int(len(d)), "publications": int(d["doi"].nunique()),
                    "families": d["family"].value_counts().to_dict(),
                    "x_per_pass_above_1": int((d["x_per_pass"] > 1).sum()),
                    "source": DATA_SOURCE, "sha256": DATA_SHA256},
           "target": "log10(STY / mg MeOH g_cat-1 h-1)", "seed": SEED,
           "model": "RandomForestRegressor(n_estimators=300, min_samples_leaf=2); "
                    "hyperparameters fixed in advance, not tuned",
           "schemes": {}}
    oof_pub = None
    for name, splits in schemes.items():
        res = {}
        for label, make in (("median", None), ("linear", _ridge), ("forest", _forest)):
            p = _oof(d, y, splits, make)
            res[label] = _metrics(y, p)
            if name == "by_publication" and label == "forest":
                oof_pub = p
        if name == "by_family":
            res["forest_per_family"] = {}
            p = _oof(d, y, splits, _forest)
            for fam in sorted(d["family"].unique()):
                m = (d["family"] == fam).to_numpy()
                res["forest_per_family"][fam] = _metrics(y[m], p[m])
        out["schemes"][name] = res

    # interval: quantile from the other folds, coverage on the held-out fold
    resid = np.abs(oof_pub - y)
    covered, widths = np.zeros(len(y), bool), []
    for tr, te in schemes["by_publication"]:
        q = float(np.quantile(resid[tr], 1.0 - ALPHA))
        covered[te] = resid[te] <= q
        widths.append(q)
    out["interval"] = {"nominal": 1.0 - ALPHA, "coverage_held_out": float(covered.mean()),
                       "half_width_log10": float(np.quantile(resid, 1.0 - ALPHA)),
                       "factor": float(10 ** np.quantile(resid, 1.0 - ALPHA)),
                       "half_width_per_fold": widths,
                       "coverage_by_family": {
                           fam: float(covered[(d["family"] == fam).to_numpy()].mean())
                           for fam in sorted(d["family"].unique())}}
    return out


# ------------------------------------------------------------------ the model
@dataclass
class StyModel:
    encoder: Encoder
    forest: object
    half_width_log10: float          # conformal, by-publication residuals
    n_train: int
    source: str = DATA_SOURCE

    def predict(self, row: dict) -> Dict[str, object]:
        """STY for one catalyst and test condition. `row` needs every name in
        NUMERIC and CATEGORICAL. Returns the median prediction, the interval,
        the derived per-pass carbon fraction and the applicability warnings."""
        import pandas as pd
        missing = [c for c in NUMERIC + CATEGORICAL if c not in row]
        if missing:
            raise KeyError(f"missing input(s): {', '.join(missing)}")
        X = self.encoder.transform(pd.DataFrame([row]))
        lg = float(self.forest.predict(X)[0])
        lo, hi = lg - self.half_width_log10, lg + self.half_width_log10
        sty = np.array([10 ** lg, 10 ** lo, 10 ** hi])
        x = carbon_per_pass(sty, row["ghsv_cm3_g_h"], row["h2_co2"])
        return {"sty_mg_g_h": float(sty[0]), "sty_lo": float(sty[1]),
                "sty_hi": float(sty[2]), "x_per_pass": float(x[0]),
                "x_lo": float(x[1]), "x_hi": float(x[2]),
                "interval": f"{1 - ALPHA:.0%} split-conformal, held-out publications",
                "outside_training": self.encoder.applicability(row)}


def fit(d=None, half_width_log10: Optional[float] = None) -> StyModel:
    """Train on all rows. The interval half-width describes unseen papers, not
    the fit: by default the recorded HALF_WIDTH_LOG10 (50 publication
    partitions of the published file). For any other data pass
    `half_width_log10`, or 0 to have it computed from one partition."""
    d = load_dataset() if d is None else d
    y = np.log10(d["sty_mg_g_h"].to_numpy(float))
    q = HALF_WIDTH_LOG10 if half_width_log10 is None else float(half_width_log10)
    if q == 0:
        splits = publication_folds(d["doi"].to_numpy())
        q = float(np.quantile(np.abs(_oof(d, y, splits, _forest) - y), 1.0 - ALPHA))
    enc = Encoder.fit(d)
    return StyModel(enc, _forest().fit(enc.transform(d), y), q, int(len(d)))
