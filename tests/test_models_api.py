"""Model and API tests on a tiny model trained from the synthetic fixture."""

from __future__ import annotations

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline

from incidentiq import config
from incidentiq.db import load
from incidentiq.features import build_features as bf
from incidentiq.models import common
from incidentiq.models.evaluate import best_f1_threshold, classification_metrics, regression_metrics
from incidentiq.preprocessing import transform


def test_metrics_are_sane():
    y = np.array([0, 0, 1, 1], dtype=bool)
    p = np.array([0.1, 0.4, 0.35, 0.8])
    m = classification_metrics(y, p, 0.5)
    assert m["confusion_matrix"] == {"tn": 2, "fp": 0, "fn": 1, "tp": 1}
    assert 0 <= m["roc_auc"] <= 1
    assert 0.05 <= best_f1_threshold(y, p) <= 0.95
    r = regression_metrics([1, 2, 3], [1, 2, 3])
    assert r["mae_hours"] == 0 and r["r2_hours"] == 1


@pytest.fixture(scope="module")
def trained(events, tmp_path_factory, monkeypatch_module):
    art = tmp_path_factory.mktemp("artifacts")
    db = tmp_path_factory.mktemp("db") / "t.db"
    monkeypatch_module.setattr(config, "ARTIFACTS_DIR", art)
    monkeypatch_module.setattr(config, "DATABASE_URL", f"sqlite:///{db}")

    cats, groups = transform.build_dimensions(events)
    fact = transform.build_fact(events, cats, groups)
    tables = {"dim_category": cats, "dim_assignment_group": groups, "fact_incidents": fact,
              "incident_events": transform.build_events(events)}
    load.run(tables, url=config.DATABASE_URL)

    creation = bf.build_creation(events, fact)
    cat, num = bf.CREATION_CATEGORICAL, bf.CREATION_NUMERIC
    clf = Pipeline([("prep", common.preprocessor(cat, num, True)),
                    ("model", LogisticRegression(max_iter=500))])
    clf.fit(creation[cat + num], creation["sla_breached"].astype(bool))
    reg = Pipeline([("prep", common.preprocessor(cat, num, True)), ("model", Ridge())])
    ok = creation["resolution_hours"].notna()
    reg.fit(creation.loc[ok, cat + num], creation.loc[ok, "resolution_hours"])
    meta = {"features": cat + num, "categorical": cat, "numeric": num}
    joblib.dump({"pipeline": clf, "threshold": 0.4, "model_name": "logreg", **meta},
                art / "sla_creation.joblib")
    joblib.dump({"pipeline": reg, "model_name": "ridge", **meta},
                art / "resolution_creation.joblib")
    return creation


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


@pytest.fixture(scope="module")
def client(trained, monkeypatch_module):
    from incidentiq.api import main

    main._bundle.cache_clear()
    main.dashboard.clear_cache()
    monkeypatch_module.setattr(main, "get_engine", lambda: load.get_engine(config.DATABASE_URL))
    return TestClient(main.app)


PAYLOAD = {"priority": 2, "category": "Category 1", "subcategory": "Subcategory 1",
           "contact_type": "phone", "initial_assignment_group": "Group 1",
           "open_hour": 14, "open_weekday": 2}


def test_model_can_predict(trained):
    b = joblib.load(config.ARTIFACTS_DIR / "sla_creation.joblib")
    p = b["pipeline"].predict_proba(trained[b["features"]].head(5))[:, 1]
    assert ((p >= 0) & (p <= 1)).all()


def test_health(client):
    body = client.get("/health").json()
    assert body["database"] == "ok" and all(body["models"].values())


def test_predict_combined(client):
    r = client.post("/api/v1/incidents/predict", json=PAYLOAD)
    assert r.status_code == 200, r.text
    body = r.json()
    assert 0 <= body["sla_breach_probability"] <= 1
    assert body["risk"] in {"low", "medium", "high"}
    assert body["estimated_resolution_hours"] >= 0


def test_unseen_category_is_handled(client):
    r = client.post("/predict/sla", json={**PAYLOAD, "category": "Category 999"})
    assert r.status_code == 200


def test_validation_rejects_bad_priority(client):
    assert client.post("/predict/sla", json={**PAYLOAD, "priority": 7}).status_code == 422


def test_summary_and_categories(client):
    s = client.get("/incidents/summary").json()
    assert s["incidents"] == 300 and 0 <= s["sla_compliance"] <= 1
    cats = client.get("/analytics/categories", params={"min_incidents": 1}).json()
    assert cats and {"category", "incidents", "sla_breach_pct"} <= set(cats[0])


def test_ui_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "IncidentIQ" in r.text


@pytest.mark.parametrize("page", ["overview", "resolution", "sla", "options"])
def test_dashboard_endpoints(client, page):
    r = client.get(f"/dashboard/{page}")
    assert r.status_code == 200, r.text


def test_dashboard_overview_matches_data(client, trained):
    k = client.get("/dashboard/overview").json()["kpis"]
    assert k["incidents"] == 300
    expected = round((~trained["sla_breached"].astype(bool)).mean() * 100, 1)
    assert k["sla_compliance_pct"] == expected


def test_heatmap_covers_every_incident(client):
    heat = client.get("/dashboard/resolution").json()["heatmap"]
    assert len(heat["counts"]) == 7 and all(len(r) == 24 for r in heat["counts"])
    assert sum(map(sum, heat["counts"])) == 300
