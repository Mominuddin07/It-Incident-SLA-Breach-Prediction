"""Model 2 - resolution-time prediction (regression).

Resolution time is heavy-tailed (median ~22 h, mean ~178 h), so models are
fit on log1p(hours) and predictions are converted back to hours for scoring.
Incidents without a resolved_at timestamp are excluded.
"""

from __future__ import annotations

import json
import logging

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from xgboost import XGBRegressor

from incidentiq import config
from incidentiq.models import common
from incidentiq.models.evaluate import regression_metrics

log = logging.getLogger(__name__)
TARGET = "resolution_hours"


def _log_target(model) -> TransformedTargetRegressor:
    return TransformedTargetRegressor(regressor=model, func=np.log1p, inverse_func=np.expm1)


def candidates(cat: list[str], num: list[str]) -> dict[str, Pipeline]:
    rs = config.RANDOM_STATE
    return {
        "baseline_median": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", _log_target(DummyRegressor(strategy="median"))),
        ]),
        "linear_regression": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=True)),
            ("model", _log_target(Ridge(alpha=1.0))),
        ]),
        "random_forest": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", _log_target(RandomForestRegressor(
                n_estimators=300, min_samples_leaf=5, n_jobs=-1, random_state=rs))),
        ]),
        "xgboost": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", _log_target(XGBRegressor(
                n_estimators=600, learning_rate=0.05, max_depth=6, subsample=0.8,
                colsample_bytree=0.8, n_jobs=-1, random_state=rs))),
        ]),
    }


def train_snapshot(snapshot: str) -> dict:
    cat, num = common.SNAPSHOTS[snapshot]
    df = common.load_snapshot(snapshot)
    df = df[df[TARGET].notna() & (df[TARGET] >= 0)]
    train, val, test = common.train_val_test(df)
    features = cat + num

    results: dict[str, dict] = {}
    for name, pipe in candidates(cat, num).items():
        pipe.fit(train[features], train[TARGET])
        results[name] = {
            "validation": regression_metrics(val[TARGET], pipe.predict(val[features]))
        }
        full = pd.concat([train, val])
        pipe.fit(full[features], full[TARGET])
        results[name]["test"] = regression_metrics(test[TARGET], pipe.predict(test[features]))
        results[name]["_pipe"] = pipe
        log.info("[%s] %-18s val MAE %.1f h | test MAE %.1f h, R2(log) %.3f", snapshot, name,
                 results[name]["validation"]["mae_hours"], results[name]["test"]["mae_hours"],
                 results[name]["test"]["r2_log"])

    # Select on validation R2 in log space: robust to the heavy tail.
    best = max((n for n in results if n != "baseline_median"),
               key=lambda n: results[n]["validation"]["r2_log"])
    joblib.dump(
        {"pipeline": results[best]["_pipe"], "features": features, "categorical": cat,
         "numeric": num, "model_name": best, "snapshot": snapshot},
        config.ARTIFACTS_DIR / f"resolution_{snapshot}.joblib",
    )
    return {
        "task": "resolution_time",
        "snapshot": snapshot,
        "selected_model": best,
        "selection_metric": "validation R2 on log1p(hours)",
        "rows": {"train": len(train), "validation": len(val), "test": len(test)},
        "models": {n: {k: v for k, v in r.items() if k != "_pipe"} for n, r in results.items()},
    }


def run() -> dict:
    config.ensure_dirs()
    out = {s: train_snapshot(s) for s in common.SNAPSHOTS}
    (config.REPORTS_DIR / "metrics_resolution.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run()
