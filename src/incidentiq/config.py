"""Central paths and settings. Override with environment variables."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.getenv("INCIDENTIQ_ROOT", Path(__file__).resolve().parents[2]))

DATA_DIR = ROOT / "data"
RAW_CSV = Path(os.getenv("INCIDENTIQ_RAW_CSV", DATA_DIR / "raw" / "incident_event_log.csv"))
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = ROOT / "reports"
ARTIFACTS_DIR = Path(os.getenv("INCIDENTIQ_ARTIFACTS", ROOT / "artifacts"))

# SQLite by default so the pipeline runs with zero setup; docker-compose sets Postgres.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'incidentiq.db'}")

DATASET_URL = (
    "https://archive.ics.uci.edu/static/public/498/"
    "incident+management+process+enriched+event+log.zip"
)

TIMESTAMP_FORMAT = "%d/%m/%Y %H:%M"
TIMESTAMP_COLS = ["opened_at", "sys_created_at", "sys_updated_at", "resolved_at", "closed_at"]

# Snapshot used for the "in-flight" model: hours after the ticket was opened.
SNAPSHOT_HOURS = 2

# Incidents opened on/after this date form the held-out test set (time-based split).
# 99% of incidents were opened Mar-May 2016; this cut leaves ~80% for training.
TEST_START = os.getenv("INCIDENTIQ_TEST_START", "2016-05-11")

RANDOM_STATE = 42


def ensure_dirs() -> None:
    for d in (PROCESSED_DIR, REPORTS_DIR, ARTIFACTS_DIR):
        d.mkdir(parents=True, exist_ok=True)
