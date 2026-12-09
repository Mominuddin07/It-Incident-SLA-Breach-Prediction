"""Shared fixtures: a small synthetic event log in the raw UCI format.

Tests never need the real 46 MB dataset, so CI stays fast and offline.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pytest

# never start the background pipeline (it downloads the real dataset) from tests
os.environ.setdefault("INCIDENTIQ_AUTO_PIPELINE", "0")

RAW_COLUMNS = [
    "number", "incident_state", "active", "reassignment_count", "reopen_count",
    "sys_mod_count", "made_sla", "caller_id", "opened_by", "opened_at", "sys_created_by",
    "sys_created_at", "sys_updated_by", "sys_updated_at", "contact_type", "location",
    "category", "subcategory", "u_symptom", "cmdb_ci", "impact", "urgency", "priority",
    "assignment_group", "assigned_to", "knowledge", "u_priority_confirmation", "notify",
    "problem_id", "rfc", "vendor", "caused_by", "closed_code", "resolved_by", "resolved_at",
    "closed_at",
]
PRIORITY = {1: "1 - Critical", 2: "2 - High", 3: "3 - Moderate", 4: "4 - Low"}
LEVEL = {1: "1 - High", 2: "2 - Medium", 3: "3 - Low"}


def _fmt(ts: pd.Timestamp) -> str:
    return f"{ts.day}/{ts.month}/{ts.year} {ts:%H:%M}"


def make_raw(n_incidents: int = 300, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    start = pd.Timestamp("2016-03-01")
    for i in range(n_incidents):
        opened = start + pd.Timedelta(minutes=int(rng.integers(0, 60 * 24 * 90)))
        prio = int(rng.choice([1, 2, 3, 4], p=[0.05, 0.05, 0.8, 0.1]))
        res_h = float(rng.exponential(30 if prio == 3 else 10))
        resolved = opened + pd.Timedelta(hours=res_h)
        closed = resolved + pd.Timedelta(days=5)
        breach = res_h > 24 or prio <= 2
        cat = f"Category {int(rng.integers(1, 6))}"
        n_events = int(rng.integers(2, 6))
        times = sorted(opened + pd.Timedelta(hours=res_h * float(u))
                       for u in rng.random(n_events - 1))
        states = ["New"] + ["Active"] * (n_events - 2) + ["Resolved"]
        for k in range(n_events):
            t = opened + pd.Timedelta(minutes=1) if k == 0 else times[k - 1]
            made_sla = not (breach and k == n_events - 1)
            rows.append({
                "number": f"INC{i:07d}", "incident_state": states[k], "active": "true",
                "reassignment_count": str(min(k, 2)), "reopen_count": "0",
                "sys_mod_count": str(k), "made_sla": str(made_sla).lower(),
                "caller_id": f"Caller {int(rng.integers(1, 50))}", "opened_by": "Opened by 1",
                "opened_at": _fmt(opened), "sys_created_by": "?", "sys_created_at": "?",
                "sys_updated_by": "Updated by 1", "sys_updated_at": _fmt(t),
                "contact_type": "Phone", "location": f"Location {int(rng.integers(1, 4))}",
                "category": cat, "subcategory": f"Subcategory {int(rng.integers(1, 4))}",
                "u_symptom": "Symptom 1", "cmdb_ci": "?", "impact": LEVEL[2], "urgency": LEVEL[2],
                "priority": PRIORITY[prio], "assignment_group": f"Group {int(rng.integers(1, 4))}",
                "assigned_to": "?" if k == 0 else "Resolver 1", "knowledge": "false",
                "u_priority_confirmation": "false", "notify": "Do Not Notify", "problem_id": "?",
                "rfc": "?", "vendor": "?", "caused_by": "?", "closed_code": "code 6",
                "resolved_by": "Resolved by 1", "resolved_at": _fmt(resolved),
                "closed_at": _fmt(closed),
            })
    return pd.DataFrame(rows, columns=RAW_COLUMNS)


@pytest.fixture(scope="session")
def raw_csv(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("raw") / "incident_event_log.csv"
    make_raw().to_csv(path, index=False)
    return str(path)


@pytest.fixture(scope="session")
def events(raw_csv):
    from incidentiq.ingestion import ingest

    ev = ingest.standardise(ingest.load_raw(raw_csv))
    ev, _ = ingest.deduplicate(ev)
    return ev.sort_values(["incident_id", "sys_mod_count", "sys_updated_at"])
