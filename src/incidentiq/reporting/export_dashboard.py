"""Export tidy CSVs for the Power BI dashboard (dashboard/data/).

Predictions are produced only for the held-out test period, by models that
never saw those incidents, so the "Predictive" page shows honest scores.
"""

from __future__ import annotations

import json
import logging

import joblib
import pandas as pd

from incidentiq import config
from incidentiq.features import build_features as bf

log = logging.getLogger(__name__)
OUT = config.ROOT / "dashboard" / "data"


def _risk(p: pd.Series, thr: float) -> pd.Series:
    return pd.cut(p, [-0.01, 0.5 * thr, thr, 1.01], labels=["low", "medium", "high"])


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fact = pd.read_parquet(config.PROCESSED_DIR / "fact_incidents.parquet")
    fact.to_csv(OUT / "fact_incidents.csv", index=False)
    for dim in ("dim_category", "dim_assignment_group"):
        pd.read_parquet(config.PROCESSED_DIR / f"{dim}.parquet").to_csv(OUT / f"{dim}.csv",
                                                                         index=False)

    creation = pd.read_parquet(config.PROCESSED_DIR / "features_creation.parquet")
    _, test = bf.time_split(creation)
    sla = joblib.load(config.ARTIFACTS_DIR / "sla_creation.joblib")
    res = joblib.load(config.ARTIFACTS_DIR / "resolution_creation.joblib")
    p = sla["pipeline"].predict_proba(test[sla["features"]])[:, 1]
    scored = test[["incident_id", "opened_at", "priority", "category",
                   "initial_assignment_group", "sla_breached", "resolution_hours"]].copy()
    scored["predicted_breach_probability"] = p.round(4)
    scored["predicted_risk"] = _risk(pd.Series(p, index=scored.index), sla["threshold"])
    scored["predicted_resolution_hours"] = res["pipeline"].predict(test[res["features"]]).round(2)
    scored.to_csv(OUT / "predictions_test_period.csv", index=False)

    rows = []
    for task in ("sla", "resolution"):
        data = json.loads((config.REPORTS_DIR / f"metrics_{task}.json").read_text())
        for snap, s in data.items():
            for model, r in s["models"].items():
                for metric, v in r["test"].items():
                    if isinstance(v, int | float):
                        rows.append({"task": task, "snapshot": snap, "model": model,
                                     "selected": model == s["selected_model"],
                                     "metric": metric, "value": v})
    metrics = pd.DataFrame(rows)
    metrics.to_csv(OUT / "model_metrics.csv", index=False)
    write_excel(fact, scored, metrics)
    log.info("Dashboard CSVs and Excel workbook written to %s", OUT)


PRIORITY_LABEL = {1: "1 - Critical", 2: "2 - High", 3: "3 - Moderate", 4: "4 - Low"}


def write_excel(fact: pd.DataFrame, scored: pd.DataFrame, metrics: pd.DataFrame) -> None:
    """One workbook for Power BI on the web: each sheet is self-contained, so the report
    needs no relationships. Helper columns (labels, month, weekday, buckets) are added
    here so no DAX/Power Query is needed to build the charts."""
    inc = fact[["incident_id", "opened_at", "priority", "contact_type", "category",
                "subcategory", "assignment_group", "location", "reassignment_count",
                "reopen_count", "made_sla", "sla_breached", "resolution_hours"]].copy()
    inc["opened_date"] = inc["opened_at"].dt.normalize()
    inc["week_start"] = (inc["opened_at"] - pd.to_timedelta(inc["opened_at"].dt.weekday, "D")
                         ).dt.normalize()
    inc["month"] = inc["opened_at"].dt.strftime("%Y-%m")
    inc["weekday"] = inc["opened_at"].dt.day_name().str[:3]
    inc["weekday_num"] = inc["opened_at"].dt.weekday + 1
    inc["hour"] = inc["opened_at"].dt.hour
    inc["priority_label"] = inc["priority"].map(PRIORITY_LABEL)
    inc["reassign_bucket"] = pd.cut(inc["reassignment_count"].astype(float),
                                    [-1, 0, 1, 2, 4, 1e9],
                                    labels=["0", "1", "2", "3-4", "5+"]).astype(str)
    inc["sla_status"] = inc["made_sla"].map({True: "Met", False: "Missed"})
    inc["breached_flag"] = inc["sla_breached"].astype(int)  # average = breach rate
    inc["met_flag"] = inc["made_sla"].astype(int)            # average = compliance
    inc["reopened_flag"] = (inc["reopen_count"] > 0).astype(int)
    inc["reassigned_flag"] = (inc["reassignment_count"] > 0).astype(int)
    inc["main_period"] = inc["opened_at"] < "2016-06-01"     # 98.9% of tickets

    pred = scored.rename(columns={"initial_assignment_group": "assignment_group"}).copy()
    pred["predicted_risk"] = pred["predicted_risk"].astype(str)
    pred["risk_order"] = pred["predicted_risk"].map({"low": 1, "medium": 2, "high": 3})
    pred["breached_flag"] = pred["sla_breached"].astype(int)

    with pd.ExcelWriter(OUT / "incidentiq_powerbi.xlsx", engine="openpyxl") as xl:
        inc.to_excel(xl, sheet_name="Incidents", index=False)
        pred.to_excel(xl, sheet_name="Predictions", index=False)
        metrics.to_excel(xl, sheet_name="ModelMetrics", index=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
