"""Stage 1 - ingest the raw ServiceNow event log.

Load CSV -> normalise missing markers -> parse timestamps -> standardise
categoricals -> de-duplicate -> write a typed parquet file.
"""

from __future__ import annotations

import io
import logging
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from incidentiq import config

log = logging.getLogger(__name__)

# Ordinal fields arrive as "2 - Medium"; we keep the numeric level.
ORDINAL_COLS = ["impact", "urgency", "priority"]
BOOL_COLS = ["active", "made_sla", "knowledge", "u_priority_confirmation"]
ID_LIKE = [
    "caller_id", "opened_by", "sys_created_by", "sys_updated_by", "location", "category",
    "subcategory", "u_symptom", "cmdb_ci", "assignment_group", "assigned_to", "problem_id",
    "rfc", "vendor", "caused_by", "closed_code", "resolved_by",
]


def download(dest: Path = config.RAW_CSV) -> Path:
    """Fetch the UCI dataset if it is not already on disk."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    log.info("Downloading %s", config.DATASET_URL)
    with urllib.request.urlopen(config.DATASET_URL, timeout=120) as resp:
        payload = resp.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        member = next(n for n in zf.namelist() if n.endswith(".csv"))
        dest.write_bytes(zf.read(member))
    return dest


def load_raw(path: Path = config.RAW_CSV) -> pd.DataFrame:
    # The source uses "?" for missing values.
    return pd.read_csv(path, na_values="?", dtype=str, keep_default_na=False)


def _ordinal_level(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.str.extract(r"^(\d+)", expand=False), errors="coerce").astype("Int8")


def standardise(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df = df.replace({"": pd.NA})

    for col in config.TIMESTAMP_COLS:
        df[col] = pd.to_datetime(df[col], format=config.TIMESTAMP_FORMAT, errors="coerce")

    for col in ORDINAL_COLS:
        df[col] = _ordinal_level(df[col])

    for col in BOOL_COLS:
        df[col] = df[col].map({"true": True, "false": False, "True": True, "False": False})
        df[col] = df[col].astype("boolean")

    for col in ["reassignment_count", "reopen_count", "sys_mod_count"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int32")

    for col in ID_LIKE + ["contact_type", "incident_state", "notify", "number"]:
        df[col] = df[col].astype("string").str.strip()

    df["contact_type"] = df["contact_type"].str.lower().str.replace(" ", "_")
    df = df.rename(columns={"number": "incident_id"})
    return df


def deduplicate(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    before = len(df)
    out = df.drop_duplicates(subset=["incident_id", "sys_mod_count", "sys_updated_at"], keep="last")
    return out.reset_index(drop=True), before - len(out)


def run(path: Path = config.RAW_CSV) -> pd.DataFrame:
    config.ensure_dirs()
    download(path)
    raw = load_raw(path)
    events = standardise(raw)
    events, n_dupes = deduplicate(events)
    events = events.sort_values(["incident_id", "sys_mod_count", "sys_updated_at"])
    out = config.PROCESSED_DIR / "events.parquet"
    events.to_parquet(out, index=False)
    log.info("Ingested %d events (%d duplicates dropped) -> %s", len(events), n_dupes, out)
    return events


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run()
