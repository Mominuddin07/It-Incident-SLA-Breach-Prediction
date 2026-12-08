"""Read-only endpoints that feed the web dashboard (served at /).

Aggregations run in pandas over `fact_incidents` so the same code works on
PostgreSQL and SQLite (SQLite has no PERCENTILE_CONT). 25K rows is small enough
to load once and cache.
"""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException

from incidentiq import config
from incidentiq.db import load

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
PRIORITY_LABEL = {1: "Critical", 2: "High", 3: "Moderate", 4: "Low"}
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _r(x, nd=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


@lru_cache(maxsize=1)
def _fact() -> pd.DataFrame:
    try:
        df = pd.read_sql("SELECT * FROM fact_incidents", load.get_engine(config.DATABASE_URL))
    except Exception as exc:
        raise HTTPException(503, "fact_incidents not found - run the pipeline first") from exc
    for c in ("opened_at", "resolved_at", "closed_at"):
        df[c] = pd.to_datetime(df[c])
    for c in ("made_sla", "sla_breached"):
        df[c] = df[c].astype(bool)
    df["resolution_hours"] = pd.to_numeric(df["resolution_hours"], errors="coerce")
    return df


def _group(df: pd.DataFrame, by: str) -> pd.DataFrame:
    g = df.groupby(by, observed=True)
    return pd.DataFrame({
        "incidents": g.size(),
        "median_resolution_h": g["resolution_hours"].median(),
        "sla_breach_pct": g["sla_breached"].mean() * 100,
    }).reset_index()


def _records(df: pd.DataFrame) -> list[dict]:
    out = []
    for row in df.to_dict("records"):
        out.append({k: (_r(v) if isinstance(v, float) else
                        int(v) if isinstance(v, np.integer) else v) for k, v in row.items()})
    return out


@router.get("/overview")
def overview() -> dict:
    f = _fact()
    main = f[f["opened_at"] < "2016-06-01"]  # 98.9% of tickets; later months are sparse
    weekly = (main.set_index("opened_at").resample("W-MON", label="left", closed="left")
              .agg(incidents=("incident_id", "size"), compliance=("made_sla", "mean"))
              .reset_index())
    weekly = weekly[weekly["incidents"] >= 50]
    return {
        "kpis": {
            "incidents": int(len(f)),
            "sla_compliance_pct": _r(f["made_sla"].mean() * 100, 1),
            "median_resolution_h": _r(f["resolution_hours"].median(), 1),
            "reopen_rate_pct": _r((f["reopen_count"] > 0).mean() * 100, 1),
            "reassigned_pct": _r((f["reassignment_count"] > 0).mean() * 100, 1),
            "first_opened": f["opened_at"].min().strftime("%Y-%m-%d"),
            "last_opened": f["opened_at"].max().strftime("%Y-%m-%d"),
        },
        "weekly": [{"week": w.strftime("%Y-%m-%d"), "incidents": int(n),
                    "sla_compliance_pct": _r(c * 100, 1)}
                   for w, n, c in weekly.itertuples(index=False)],
        "priority": _records(_group(f.assign(priority=f["priority"].map(PRIORITY_LABEL)),
                                    "priority").set_index("priority")
                             .reindex(list(PRIORITY_LABEL.values())).reset_index()),
        "top_categories": _records(_group(f, "category")
                                   .sort_values("incidents", ascending=False).head(10)),
    }


@router.get("/resolution")
def resolution() -> dict:
    f = _fact()
    buckets = pd.cut(f["reassignment_count"].astype(float), [-1, 0, 1, 2, 4, 1e9],
                     labels=["0", "1", "2", "3-4", "5+"])
    cats = _group(f, "category")
    cats = cats[cats["incidents"] >= 200].sort_values("median_resolution_h", ascending=False)
    heat = (f.assign(wd=f["opened_at"].dt.weekday, hr=f["opened_at"].dt.hour)
            .groupby(["wd", "hr"]).size().unstack(fill_value=0)
            .reindex(index=range(7), columns=range(24), fill_value=0))
    res = f["resolution_hours"].dropna()
    return {
        "distribution": {
            "median_h": _r(res.median(), 1), "mean_h": _r(res.mean(), 1),
            "p90_h": _r(res.quantile(0.9), 1),
            "within_4h_pct": _r((res <= 4).mean() * 100, 1),
            "over_7d_pct": _r((res > 168).mean() * 100, 1),
        },
        "reassignments": _records(_group(f.assign(reassignments=buckets), "reassignments")),
        "slowest_categories": _records(cats.head(12)),
        "heatmap": {"weekdays": WEEKDAYS, "hours": list(range(24)),
                    "counts": heat.values.tolist()},
        "spearman_reassign_resolution": _r(
            f[["reassignment_count", "resolution_hours"]].astype(float)
            .corr("spearman").iloc[0, 1], 3),
    }


@router.get("/sla")
def sla() -> dict:
    f = _fact()
    month = _group(f.assign(month=f["opened_at"].dt.strftime("%Y-%m")), "month")
    month = month[month["incidents"] >= 100]
    groups = _group(f, "assignment_group")
    groups = groups[groups["incidents"] >= 100].sort_values("sla_breach_pct", ascending=False)
    cats = _group(f, "category")
    cats = cats[cats["incidents"] >= 200].sort_values("sla_breach_pct", ascending=False)
    return {
        "met": int(f["made_sla"].sum()),
        "missed": int((~f["made_sla"]).sum()),
        "monthly": _records(month),
        "worst_groups": _records(groups.head(10)),
        "categories": _records(cats.head(12)),
    }


@lru_cache(maxsize=1)
def _predictions() -> pd.DataFrame:
    path = config.ROOT / "dashboard" / "data" / "predictions_test_period.csv"
    if not path.exists():
        raise HTTPException(503, "predictions not found - run the pipeline first")
    return pd.read_csv(path, parse_dates=["opened_at"])


@router.get("/predictive")
def predictive() -> dict:
    p = _predictions()
    bands = (p.groupby("predicted_risk")
             .agg(tickets=("incident_id", "size"), actual_breach=("sla_breached", "mean"))
             .reindex(["low", "medium", "high"]).reset_index())
    metrics = json.loads((config.REPORTS_DIR / "metrics_sla.json").read_text())["creation"]
    comparison = [
        {"model": name, "selected": name == metrics["selected_model"],
         **{k: _r(r["test"][k], 3) for k in ("roc_auc", "pr_auc", "precision", "recall", "f1")}}
        for name, r in metrics["models"].items()
    ]
    top = p.sort_values("predicted_breach_probability", ascending=False).head(15)
    return {
        "test_start": config.TEST_START,
        "test_tickets": int(len(p)),
        "base_rate_pct": _r(p["sla_breached"].mean() * 100, 1),
        "high_risk": int((p["predicted_risk"] == "high").sum()),
        "bands": [{"band": b, "tickets": int(t), "actual_breach_pct": _r(a * 100, 1)}
                  for b, t, a in bands.itertuples(index=False)],
        "comparison": comparison,
        "top_risk": [
            {"incident_id": r.incident_id, "opened_at": r.opened_at.strftime("%Y-%m-%d %H:%M"),
             "priority": int(r.priority), "category": r.category,
             "group": r.initial_assignment_group,
             "probability": _r(r.predicted_breach_probability, 3),
             "predicted_hours": _r(r.predicted_resolution_hours, 1),
             "actually_breached": bool(r.sla_breached)}
            for r in top.itertuples()
        ],
    }


@router.get("/options")
def options() -> dict:
    """Dropdown values for the prediction form (most common first)."""
    f = _fact()

    def top(col, n=60):
        return f[col].value_counts().head(n).index.astype(str).tolist()

    return {"category": top("category"), "subcategory": top("subcategory", 80),
            "initial_assignment_group": top("initial_assignment_group"),
            "location": top("location")}


def clear_cache() -> None:
    _fact.cache_clear()
    _predictions.cache_clear()
