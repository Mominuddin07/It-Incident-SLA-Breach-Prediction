"""Ablation: how much does the ambiguous `knowledge` flag add to the creation SLA model?

`knowledge` is recorded on the first event for most tickets, but UCI documents it
as "a knowledge-base document was used to resolve the incident". We exclude it
from production features and record its effect here so the choice is auditable.
"""

from __future__ import annotations

import json
import logging

import pandas as pd
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from incidentiq import config
from incidentiq.features import build_features as bf
from incidentiq.models import common
from incidentiq.models.evaluate import best_f1_threshold, classification_metrics

log = logging.getLogger(__name__)


def _score(df: pd.DataFrame, numeric: list[str]) -> dict:
    cat = bf.CREATION_CATEGORICAL
    train, val, test = common.train_val_test(df)
    y_tr = train["sla_breached"].astype(bool).values
    pipe = Pipeline([
        ("prep", common.preprocessor(cat, numeric, scale=False)),
        ("model", XGBClassifier(n_estimators=500, learning_rate=0.05, max_depth=6,
                                subsample=0.8, colsample_bytree=0.8,
                                scale_pos_weight=float((~y_tr).sum() / y_tr.sum()),
                                n_jobs=-1, random_state=config.RANDOM_STATE)),
    ])
    pipe.fit(train[cat + numeric], y_tr)
    p_val = pipe.predict_proba(val[cat + numeric])[:, 1]
    thr = best_f1_threshold(val["sla_breached"].astype(bool), p_val)
    full = pd.concat([train, val])
    pipe.fit(full[cat + numeric], full["sla_breached"].astype(bool).values)
    p = pipe.predict_proba(test[cat + numeric])[:, 1]
    return classification_metrics(test["sla_breached"].astype(bool).values, p, thr)


def run() -> dict:
    events = pd.read_parquet(config.PROCESSED_DIR / "events.parquet")
    first = events.sort_values(["incident_id", "sys_mod_count"]).groupby("incident_id").first()
    df = common.load_snapshot("creation").set_index("incident_id")
    df["knowledge"] = first["knowledge"].astype(float)
    df = df.reset_index()

    without = _score(df, bf.CREATION_NUMERIC)
    with_k = _score(df, bf.CREATION_NUMERIC + ["knowledge"])
    out = {"without_knowledge": without, "with_knowledge": with_k}
    (config.REPORTS_DIR / "ablation_knowledge.json").write_text(json.dumps(out, indent=2))
    log.info("ROC-AUC without knowledge %.3f | with %.3f", without["roc_auc"], with_k["roc_auc"])
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run()
