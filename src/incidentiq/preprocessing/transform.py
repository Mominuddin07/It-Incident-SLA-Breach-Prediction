"""Stage 3 - turn the event log into an analytical star schema.

Outputs
-------
incident_events       one row per state change (trimmed columns)
fact_incidents        one row per incident with final outcome + derived measures
dim_category          category / subcategory lookup
dim_assignment_group  assignment group lookup
"""

from __future__ import annotations

import logging

import pandas as pd

from incidentiq import config

log = logging.getLogger(__name__)

EVENT_COLS = [
    "incident_id", "sys_mod_count", "sys_updated_at", "incident_state", "active",
    "assignment_group", "assigned_to", "reassignment_count", "reopen_count", "made_sla",
    "priority",
]


def build_events(events: pd.DataFrame) -> pd.DataFrame:
    out = events[EVENT_COLS].copy()
    out = out.rename(columns={"sys_updated_at": "event_at", "incident_state": "state"})
    return out.sort_values(["incident_id", "sys_mod_count", "event_at"]).reset_index(drop=True)


def build_dimensions(events: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    cats = (
        events[["category", "subcategory"]]
        .fillna({"category": "Unknown", "subcategory": "Unknown"})
        .drop_duplicates()
        .sort_values(["category", "subcategory"])
        .reset_index(drop=True)
    )
    cats.insert(0, "category_id", range(1, len(cats) + 1))

    groups = (
        events[["assignment_group"]]
        .fillna("Unassigned")
        .drop_duplicates()
        .sort_values("assignment_group")
        .reset_index(drop=True)
    )
    groups.insert(0, "assignment_group_id", range(1, len(groups) + 1))
    return cats, groups


def build_fact(events: pd.DataFrame, cats: pd.DataFrame, groups: pd.DataFrame) -> pd.DataFrame:
    ev = events.sort_values(["incident_id", "sys_mod_count", "sys_updated_at"])
    g = ev.groupby("incident_id", sort=False)
    first, last = g.first(), g.last()

    fact = pd.DataFrame(index=first.index)
    fact["opened_at"] = first["opened_at"]
    fact["resolved_at"] = last["resolved_at"]
    fact["closed_at"] = last["closed_at"]
    fact["priority"] = last["priority"]
    fact["impact"] = last["impact"]
    fact["urgency"] = last["urgency"]
    fact["initial_priority"] = first["priority"]
    fact["contact_type"] = first["contact_type"]
    fact["location"] = last["location"]
    fact["category"] = last["category"].fillna("Unknown")
    fact["subcategory"] = last["subcategory"].fillna("Unknown")
    fact["assignment_group"] = last["assignment_group"].fillna("Unassigned")
    fact["initial_assignment_group"] = first["assignment_group"].fillna("Unassigned")
    fact["reassignment_count"] = last["reassignment_count"]
    fact["reopen_count"] = last["reopen_count"]
    fact["update_count"] = last["sys_mod_count"]
    fact["event_count"] = g.size()
    fact["knowledge"] = last["knowledge"]
    fact["closed_code"] = last["closed_code"]
    fact["made_sla"] = last["made_sla"]
    fact["sla_breached"] = ~last["made_sla"]
    fact["resolution_hours"] = (
        (fact["resolved_at"] - fact["opened_at"]).dt.total_seconds() / 3600
    ).round(3)

    fact = fact.reset_index()
    fact = fact.merge(cats, on=["category", "subcategory"], how="left")
    fact = fact.merge(groups, on="assignment_group", how="left")
    return fact


def run(events: pd.DataFrame) -> dict[str, pd.DataFrame]:
    config.ensure_dirs()
    cats, groups = build_dimensions(events)
    tables = {
        "incident_events": build_events(events),
        "fact_incidents": build_fact(events, cats, groups),
        "dim_category": cats,
        "dim_assignment_group": groups,
    }
    for name, df in tables.items():
        df.to_parquet(config.PROCESSED_DIR / f"{name}.parquet", index=False)
        log.info("%-22s %8d rows", name, len(df))
    return tables
