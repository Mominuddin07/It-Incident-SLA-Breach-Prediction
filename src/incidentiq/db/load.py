"""Load the star schema into PostgreSQL (or SQLite for zero-setup local runs)."""

from __future__ import annotations

import logging

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from incidentiq import config

log = logging.getLogger(__name__)

# Parents before children so foreign keys resolve.
LOAD_ORDER = ["dim_category", "dim_assignment_group", "fact_incidents", "incident_events"]


def get_engine(url: str = config.DATABASE_URL) -> Engine:
    return create_engine(url, future=True)


def _apply_schema(engine: Engine) -> None:
    sql = (config.ROOT / "sql" / "schema.sql").read_text()
    if engine.dialect.name == "sqlite":
        # SQLite: let pandas create the tables; it ignores NUMERIC/SMALLINT details anyway.
        with engine.begin() as conn:
            for table in reversed(LOAD_ORDER):
                conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        return
    with engine.begin() as conn:
        for stmt in (s.strip() for s in sql.split(";")):
            body = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--"))
            if body.strip():
                conn.execute(text(body))


def run(tables: dict[str, pd.DataFrame], url: str = config.DATABASE_URL) -> None:
    engine = get_engine(url)
    _apply_schema(engine)
    mode = "replace" if engine.dialect.name == "sqlite" else "append"
    for name in LOAD_ORDER:
        df = tables[name]
        df.to_sql(name, engine, if_exists=mode, index=False, chunksize=10_000, method="multi")
        log.info("loaded %-22s %8d rows into %s", name, len(df), engine.dialect.name)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            for ddl in (
                "CREATE INDEX IF NOT EXISTS ix_fact_opened ON fact_incidents (opened_at)",
                "CREATE INDEX IF NOT EXISTS ix_ev_inc ON incident_events (incident_id)",
            ):
                conn.execute(text(ddl))
