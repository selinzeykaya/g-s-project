"""Train, tune and compare RF / XGBoost / LightGBM with spatial (block) cross-validation.

Target: log(unit_tl_m2); metrics are reported in TL/m² after back-transformation.
Every run is stored as a new model version in models/ (model_vN.joblib + registry.json),
so the web application can show the accuracy before and after an update.
Run:  python src/train.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).parent))
import features as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "regression_dataset.csv"
UPLOADS = ROOT / "data" / "uploads" / "labels_uploaded.csv"
MODELS = ROOT / "models"
REGISTRY = MODELS / "registry.json"
FIG = ROOT / "outputs" / "figures"
TAB = ROOT / "outputs" / "tables"
BLOCK_M = 2000
N_FOLDS = 5
SEED = 42

LANDCOVER = ["10", "20", "30", "40", "50", "60", "80", "90", "95", "100", "NA"]

PARAM_GRID = {
    "RandomForest": [
        dict(n_estimators=300, max_features=1.0, min_samples_leaf=1, max_depth=None),
        dict(n_estimators=500, max_features=0.5, min_samples_leaf=2, max_depth=None),
        dict(n_estimators=500, max_features=0.33, min_samples_leaf=3, max_depth=14),
    ],
    "XGBoost": [
        dict(n_estimators=300, learning_rate=0.1, max_depth=6, subsample=1.0, colsample_bytree=1.0),
        dict(n_estimators=600, learning_rate=0.03, max_depth=4, subsample=0.8, colsample_bytree=0.7),
        dict(n_estimators=1000, learning_rate=0.02, max_depth=3, subsample=0.7, colsample_bytree=0.6,
             min_child_weight=3, reg_lambda=2.0),
    ],
    "LightGBM": [
        dict(n_estimators=300, learning_rate=0.1, num_leaves=31, min_child_samples=20),
        dict(n_estimators=600, learning_rate=0.03, num_leaves=15, min_child_samples=10,
             subsample=0.8, subsample_freq=1, colsample_bytree=0.7),
        dict(n_estimators=1000, learning_rate=0.02, num_leaves=7, min_child_samples=8,
             subsample=0.7, subsample_freq=1, colsample_bytree=0.6, reg_lambda=2.0),
    ],
}


def make_model(name, params):
    if name == "RandomForest":
        return RandomForestRegressor(random_state=SEED, n_jobs=-1, **params)
    if name == "XGBoost":
        return xgb.XGBRegressor(random_state=SEED, n_jobs=-1, tree_method="hist", **params)
    return lgb.LGBMRegressor(random_state=SEED, n_jobs=-1, verbose=-1, **params)


def design_matrix(feats: pd.DataFrame) -> pd.DataFrame:
    """One-hot encode categoricals with FIXED categories, so every run has the same columns."""
    X = feats[F.NUMERIC].astype(float).copy()
    cats = {"imar_grup": F.IMAR_GROUPS, "tapu_durumu": F.TAPU_GROUPS, "landcover": LANDCOVER}
    for col, levels in cats.items():
        v = feats[col].astype(str)
        for lv in levels:
            X[f"{col}={lv}"] = (v == lv).astype(float)
    return X


def spatial_blocks(x, y, size=BLOCK_M):
    return (np.floor(np.asarray(x) / size).astype(int) * 100000 + np.floor(np.asarray(y) / size).astype(int))


def metrics(y_log, p_log):
    yt, pt = np.exp(y_log), np.exp(p_log)
    return {"R2_log": r2_score(y_log, p_log), "R2_TL": r2_score(yt, pt),
            "RMSE_TL": float(np.sqrt(mean_squared_error(yt, pt))), "MAE_TL": mean_absolute_error(yt, pt),
            "MAPE_%": float(np.median(np.abs(pt - yt) / yt) * 100)}


def load_training_table() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    df["kaynak"] = "ilan (2026-12)"
    if UPLOADS.exists():
        up = pd.read_csv(UPLOADS)
        up["kaynak"] = "yüklenen"
        df = pd.concat([df, up], ignore_index=True)
    return df


def cross_validate(X, y, groups):
    folds = list(GroupKFold(n_splits=N_FOLDS).split(X, y, groups))
    rows, oof_all = [], {}
    for name, grid in PARAM_GRID.items():
        for i, params in enumerate(grid, 1):
            oof = np.zeros(len(y))
            t = time.time()
            for tr, te in folds:
                m = make_model(name, params).fit(X.iloc[tr], y[tr])
                oof[te] = m.predict(X.iloc[te])
            r = {"model": name, "trial": i, "params": json.dumps(params), **metrics(y, oof),
                 "seconds": round(time.time() - t, 1)}
            rows.append(r)
            oof_all[(name, i)] = oof
            print(f"{name:12s} trial {i}: R2_log={r['R2_log']:.3f} R2_TL={r['R2_TL']:.3f} "
                  f"RMSE={r['RMSE_TL']:,.0f} TL/m2")
    return pd.DataFrame(rows), oof_all


def registry():
    return json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {"versions": []}


def explain(model, X, tag):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shap
    sv = shap.TreeExplainer(model).shap_values(X)
    imp = pd.Series(np.abs(sv).mean(axis=0), index=X.columns).sort_values(ascending=False)
    imp.rename("mean_abs_shap").to_csv(TAB / f"shap_importance_{tag}.csv", encoding="utf-8-sig")
    plt.figure()
    shap.summary_plot(sv, X, show=False, max_display=20)
    plt.tight_layout()
    plt.savefig(FIG / f"shap_summary_{tag}.png", dpi=180)
    plt.close("all")
    plt.figure()
    shap.summary_plot(sv, X, plot_type="bar", show=False, max_display=20)
    plt.tight_layout()
    plt.savefig(FIG / f"shap_bar_{tag}.png", dpi=180)
    plt.close("all")
    return imp


def run(note: str = "ilk eğitim") -> dict:
    for p in (MODELS, FIG, TAB):
        p.mkdir(parents=True, exist_ok=True)
    df = load_training_table()
    # always recompute from the stored layers: uploaded rows get exactly the same features
    feats = F.compute_features(df)
    X = design_matrix(feats)
    y = np.log(df["unit_tl_m2"].values)
    groups = spatial_blocks(df["x"], df["y"])

    res, oof = cross_validate(X, y, groups)
    best_per_model = res.loc[res.groupby("model")["R2_log"].idxmax()].sort_values("R2_log", ascending=False)
    best = best_per_model.iloc[0]
    params = json.loads(best["params"])
    model = make_model(best["model"], params).fit(X, y)

    reg = registry()
    version = len(reg["versions"]) + 1
    tag = f"v{version}"
    res.to_csv(TAB / f"cv_all_trials_{tag}.csv", index=False, encoding="utf-8-sig")
    best_per_model.to_csv(TAB / f"model_comparison_{tag}.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({"id": df.get("id"), "x": df["x"], "y": df["y"], "observed": np.exp(y),
                  "predicted_cv": np.exp(oof[(best["model"], int(best["trial"]))])}).to_csv(
        TAB / f"cv_predictions_{tag}.csv", index=False, encoding="utf-8-sig")
    imp = explain(model, X, tag)

    meta = {"version": tag, "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note,
            "model": best["model"], "params": params, "n_train": int(len(y)),
            "n_uploaded": int((df["kaynak"] == "yüklenen").sum()),
            "cv": {k: float(best[k]) for k in ["R2_log", "R2_TL", "RMSE_TL", "MAE_TL", "MAPE_%"]},
            "cv_scheme": f"GroupKFold({N_FOLDS}) on {BLOCK_M} m spatial blocks",
            "columns": list(X.columns), "top_features": imp.head(10).round(4).to_dict()}
    joblib.dump({"model": model, "meta": meta}, MODELS / f"model_{tag}.joblib")
    reg["versions"].append(meta)
    reg["current"] = tag
    REGISTRY.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nBest:", best["model"], params, "\nsaved", tag)
    print(best_per_model[["model", "trial", "R2_log", "R2_TL", "RMSE_TL", "MAE_TL", "MAPE_%"]].round(3))
    return meta


def load_current():
    reg = registry()
    obj = joblib.load(MODELS / f"model_{reg['current']}.joblib")
    return obj["model"], obj["meta"]


def predict(feats: pd.DataFrame, model=None, meta=None) -> np.ndarray:
    if model is None:
        model, meta = load_current()
    X = design_matrix(feats)[meta["columns"]]
    return np.exp(model.predict(X))


if __name__ == "__main__":
    run()
