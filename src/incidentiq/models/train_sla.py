"""Model 1 - SLA breach risk (binary classification).

Candidates are compared on a time-ordered validation slice; the winner is
refit on train+validation and scored once on the held-out test period.
"""

from __future__ import annotations

import json
import logging

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from incidentiq import config
from incidentiq.models import common
from incidentiq.models.evaluate import best_f1_threshold, classification_metrics

log = logging.getLogger(__name__)
TARGET = "sla_breached"


def candidates(cat: list[str], num: list[str], pos_weight: float) -> dict[str, Pipeline]:
    rs = config.RANDOM_STATE
    return {
        "baseline_prior": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", DummyClassifier(strategy="prior")),
        ]),
        "logistic_regression": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=True)),
            ("model", LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5)),
        ]),
        "random_forest": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", RandomForestClassifier(n_estimators=400, min_samples_leaf=3,
                                             class_weight="balanced_subsample",
                                             n_jobs=-1, random_state=rs)),
        ]),
        "xgboost": Pipeline([
            ("prep", common.preprocessor(cat, num, scale=False)),
            ("model", XGBClassifier(n_estimators=500, learning_rate=0.05, max_depth=6,
                                    subsample=0.8, colsample_bytree=0.8,
                                    scale_pos_weight=pos_weight, eval_metric="logloss",
                                    n_jobs=-1, random_state=rs)),
        ]),
    }


def train_snapshot(snapshot: str) -> dict:
    cat, num = common.SNAPSHOTS[snapshot]
    df = common.load_snapshot(snapshot)
    train, val, test = common.train_val_test(df)
    features = cat + num
    y_tr, y_va, y_te = (d[TARGET].astype(bool).values for d in (train, val, test))
    pos_weight = float((~y_tr).sum() / max(y_tr.sum(), 1))

    results: dict[str, dict] = {}
    for name, pipe in candidates(cat, num, pos_weight).items():
        pipe.fit(train[features], y_tr)
        p_va = pipe.predict_proba(val[features])[:, 1]
        thr = 0.5 if name == "baseline_prior" else best_f1_threshold(y_va, p_va)
        results[name] = {"validation": classification_metrics(y_va, p_va, thr)}
        # Test scores for every candidate are reported for comparison only; they are
        # not used for selection.
        full = pd.concat([train, val])
        pipe.fit(full[features], full[TARGET].astype(bool).values)
        p_te = pipe.predict_proba(test[features])[:, 1]
        results[name]["test"] = classification_metrics(y_te, p_te, thr)
        results[name]["_pipe"] = pipe
        log.info("[%s] %-20s val PR-AUC %.3f | test ROC-AUC %.3f F1 %.3f", snapshot, name,
                 results[name]["validation"]["pr_auc"], results[name]["test"]["roc_auc"],
                 results[name]["test"]["f1"])

    best = max((n for n in results if n != "baseline_prior"),
               key=lambda n: results[n]["validation"]["pr_auc"])
    bundle = {
        "pipeline": results[best]["_pipe"],
        "features": features,
        "categorical": cat,
        "numeric": num,
        "threshold": results[best]["test"]["threshold"],
        "model_name": best,
        "snapshot": snapshot,
    }
    joblib.dump(bundle, config.ARTIFACTS_DIR / f"sla_{snapshot}.joblib")

    summary = {
        "task": "sla_breach",
        "snapshot": snapshot,
        "selected_model": best,
        "selection_metric": "validation PR-AUC",
        "rows": {"train": len(train), "validation": len(val), "test": len(test)},
        "models": {n: {k: v for k, v in r.items() if k != "_pipe"} for n, r in results.items()},
    }
    if hasattr(results[best]["_pipe"].named_steps["model"], "feature_importances_"):
        summary["top_features"] = top_features(results[best]["_pipe"])
    return summary


def top_features(pipe: Pipeline, k: int = 15) -> list[dict]:
    names = pipe.named_steps["prep"].get_feature_names_out()
    imp = pipe.named_steps["model"].feature_importances_
    order = imp.argsort()[::-1][:k]
    return [{"feature": str(names[i]), "importance": round(float(imp[i]), 4)} for i in order]


def run() -> dict:
    config.ensure_dirs()
    out = {s: train_snapshot(s) for s in common.SNAPSHOTS}
    (config.REPORTS_DIR / "metrics_sla.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run()
