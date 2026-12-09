"""IncidentIQ REST API.

    uvicorn incidentiq.api.main:app --reload
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from incidentiq import config
from incidentiq.api import dashboard
from incidentiq.db.load import get_engine


class IncidentIn(BaseModel):
    """Attributes known when a ticket is opened."""

    priority: int = Field(3, ge=1, le=4, description="1=Critical ... 4=Low")
    impact: int = Field(2, ge=1, le=3)
    urgency: int = Field(2, ge=1, le=3)
    category: str = Field("Unknown", examples=["Category 26"])
    subcategory: str = Field("Unknown", examples=["Subcategory 174"])
    u_symptom: str = Field("Unknown", examples=["Symptom 491"])
    location: str = Field("Unknown", examples=["Location 204"])
    contact_type: Literal["phone", "self_service", "email", "ivr", "direct_opening"] = "phone"
    initial_assignment_group: str = Field("Unassigned", examples=["Group 70"])
    u_priority_confirmation: bool = False
    open_hour: int = Field(..., ge=0, le=23)
    open_weekday: int = Field(..., ge=0, le=6, description="0=Monday")
    backlog_at_open: int | None = Field(None, ge=0, description="Open tickets at intake")
    opened_last_24h: int | None = Field(None, ge=0)
    caller_prior_incidents: int | None = Field(None, ge=0)


class SlaOut(BaseModel):
    sla_breach_probability: float
    risk: Literal["low", "medium", "high"]
    threshold: float
    model: str


class ResolutionOut(BaseModel):
    estimated_resolution_hours: float
    model: str


class CombinedOut(SlaOut):
    estimated_resolution_hours: float


@lru_cache(maxsize=4)
def _bundle(name: str) -> dict:
    path = config.ARTIFACTS_DIR / f"{name}.joblib"
    if not path.exists():
        raise HTTPException(503, f"Model artifact {path.name} not found - run the pipeline first")
    return joblib.load(path)


def _frame(inc: IncidentIn, bundle: dict) -> pd.DataFrame:
    """One-row frame in the training column order; unknown numerics become NaN (imputed)."""
    row = inc.model_dump()
    row["is_weekend"] = int(inc.open_weekday >= 5)
    row["u_priority_confirmation"] = float(inc.u_priority_confirmation)
    df = pd.DataFrame([row]).reindex(columns=bundle["features"])
    df[bundle["numeric"]] = df[bundle["numeric"]].astype(float)
    df[bundle["categorical"]] = df[bundle["categorical"]].astype(str)
    return df


def _risk(p: float, thr: float) -> str:
    if p >= thr:
        return "high"
    if p >= 0.5 * thr:
        return "medium"
    return "low"


def predict_sla(inc: IncidentIn) -> SlaOut:
    b = _bundle("sla_creation")
    p = float(b["pipeline"].predict_proba(_frame(inc, b))[0, 1])
    return SlaOut(sla_breach_probability=round(p, 4), risk=_risk(p, b["threshold"]),
                  threshold=b["threshold"], model=b["model_name"])


def predict_resolution(inc: IncidentIn) -> ResolutionOut:
    b = _bundle("resolution_creation")
    hours = float(b["pipeline"].predict(_frame(inc, b))[0])
    return ResolutionOut(estimated_resolution_hours=round(max(hours, 0.0), 2),
                         model=b["model_name"])


def _bootstrap() -> None:
    """Run the pipeline in the background when the app starts with no data or models.

    Lets the service work on hosts that only run `pip install` + `uvicorn` (no separate
    pipeline step). Disable with INCIDENTIQ_AUTO_PIPELINE=0.
    """
    app.state.pipeline = "running"
    try:
        from incidentiq import pipeline

        code = pipeline.main([])
        app.state.pipeline = "done" if code == 0 else "failed"
    except Exception:  # pragma: no cover - logged and surfaced via /health
        logging.getLogger("incidentiq.api").exception("Background pipeline failed")
        app.state.pipeline = "failed"


@asynccontextmanager
async def lifespan(_: FastAPI):
    app.state.started = time.time()
    app.state.pipeline = "not needed"
    missing = not (config.ARTIFACTS_DIR / "sla_creation.joblib").exists()
    if missing and os.getenv("INCIDENTIQ_AUTO_PIPELINE", "1") != "0":
        threading.Thread(target=_bootstrap, daemon=True).start()
    yield


app = FastAPI(
    title="IncidentIQ",
    version="1.0.0",
    description="IT incident analytics and SLA-risk prediction on the UCI ServiceNow event log.",
    lifespan=lifespan,
)
app.include_router(dashboard.router)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def ui() -> FileResponse:
    """The web dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


def _query(sql: str, **params) -> list[dict]:
    with get_engine().connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(sql), params)]


@app.get("/health")
def health() -> dict:
    models = {n: (config.ARTIFACTS_DIR / f"{n}.joblib").exists()
              for n in ("sla_creation", "resolution_creation")}
    try:
        _query("SELECT 1 AS ok")
        db = "ok"
    except Exception as exc:  # pragma: no cover - surfaced to the caller
        db = f"error: {exc.__class__.__name__}"
    return {"status": "ok" if db == "ok" and all(models.values()) else "degraded",
            "database": db, "models": models,
            "pipeline": getattr(app.state, "pipeline", "unknown"),
            "uptime_s": round(time.time() - getattr(app.state, "started", time.time()), 1)}


@app.get("/metrics")
def metrics() -> dict:
    out = {}
    for name in ("metrics_sla", "metrics_resolution"):
        path = config.REPORTS_DIR / f"{name}.json"
        if path.exists():
            data = json.loads(path.read_text())
            out[name] = {snap: {"selected_model": s["selected_model"],
                                "test": s["models"][s["selected_model"]]["test"]}
                         for snap, s in data.items()}
    return out


@app.get("/incidents/summary")
def incidents_summary() -> dict:
    row = _query("""
        SELECT COUNT(*) AS incidents,
               AVG(CASE WHEN made_sla THEN 1.0 ELSE 0.0 END) AS sla_compliance,
               AVG(resolution_hours) AS mean_resolution_hours,
               AVG(CASE WHEN reopen_count > 0 THEN 1.0 ELSE 0.0 END) AS reopen_rate,
               AVG(CASE WHEN reassignment_count > 0 THEN 1.0 ELSE 0.0 END) AS reassigned_rate
        FROM fact_incidents
    """)[0]
    return {k: (round(float(v), 4) if v is not None else None) for k, v in row.items()}


@app.get("/analytics/categories")
def analytics_categories(limit: int = Query(10, ge=1, le=100),
                         min_incidents: int = Query(100, ge=1)) -> list[dict]:
    return _query("""
        SELECT category,
               COUNT(*) AS incidents,
               ROUND(AVG(resolution_hours), 2) AS mean_resolution_hours,
               ROUND(100.0 * AVG(CASE WHEN sla_breached THEN 1.0 ELSE 0.0 END), 2) AS sla_breach_pct
        FROM fact_incidents
        GROUP BY category
        HAVING COUNT(*) >= :min_incidents
        ORDER BY incidents DESC
        LIMIT :limit
    """, min_incidents=min_incidents, limit=limit)


@app.get("/analytics/priority")
def analytics_priority() -> list[dict]:
    return _query("""
        SELECT priority,
               COUNT(*) AS incidents,
               ROUND(AVG(resolution_hours), 2) AS mean_resolution_hours,
               ROUND(100.0 * AVG(CASE WHEN sla_breached THEN 1.0 ELSE 0.0 END), 2) AS sla_breach_pct
        FROM fact_incidents
        GROUP BY priority
        ORDER BY priority
    """)


@app.post("/predict/sla", response_model=SlaOut)
def post_predict_sla(inc: IncidentIn) -> SlaOut:
    return predict_sla(inc)


@app.post("/predict/resolution", response_model=ResolutionOut)
def post_predict_resolution(inc: IncidentIn) -> ResolutionOut:
    return predict_resolution(inc)


@app.post("/api/v1/incidents/predict", response_model=CombinedOut)
def predict_incident(inc: IncidentIn) -> CombinedOut:
    sla = predict_sla(inc)
    res = predict_resolution(inc)
    return CombinedOut(**sla.model_dump(),
                       estimated_resolution_hours=res.estimated_resolution_hours)
