"""Stage 4 - leakage-safe feature snapshots.

Every feature must be knowable at the prediction time. Two snapshots:

* ``creation``  - the moment the ticket is opened. Only intake attributes,
  calendar features and system load computed from *other* tickets.
* ``inflight``  - SNAPSHOT_HOURS after opening, for tickets that are still
  open and have not yet breached SLA. Adds the ticket's own history so far.

Never used as features: resolved_at, closed_at, closed_code, resolved_by,
final reassignment/reopen/update counts, final made_sla, knowledge.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from incidentiq import config

log = logging.getLogger(__name__)

CREATION_CATEGORICAL = [
    "category", "subcategory", "u_symptom", "location", "contact_type",
    "initial_assignment_group",
]
# `knowledge` is deliberately excluded: UCI defines it as "a knowledge-base document
# was used to resolve the incident", i.e. outcome-flavoured. See models/ablation.py.
CREATION_NUMERIC = [
    "priority", "impact", "urgency", "u_priority_confirmation",
    "open_hour", "open_weekday", "is_weekend", "backlog_at_open", "opened_last_24h",
    "caller_prior_incidents",
]
INFLIGHT_CATEGORICAL = CREATION_CATEGORICAL + ["state_at_snapshot", "group_at_snapshot"]
INFLIGHT_NUMERIC = CREATION_NUMERIC + [
    "reassignments_so_far", "reopens_so_far", "updates_so_far", "is_assigned",
    "hours_since_last_update",
]
TARGETS = ["sla_breached", "resolution_hours"]


def _first_events(events: pd.DataFrame) -> pd.DataFrame:
    ev = events.sort_values(["incident_id", "sys_mod_count", "sys_updated_at"])
    return ev.groupby("incident_id", sort=False).first()


def _effective_end(first: pd.DataFrame) -> pd.Series:
    # When a ticket stopped counting as open (resolution, else closure).
    return first["resolved_at"].fillna(first["closed_at"])


def _system_load(opened: pd.Series, ended: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Open backlog and arrivals in the previous 24h at each ticket's open time.

    Both only depend on tickets opened strictly earlier, so they are known then.
    """
    open_sorted = np.sort(opened.values)
    end_sorted = np.sort(ended.dropna().values)
    t = opened.values
    opened_before = np.searchsorted(open_sorted, t, side="left")
    ended_before = np.searchsorted(end_sorted, t, side="right")
    backlog = opened_before - ended_before
    last_24h = opened_before - np.searchsorted(open_sorted, t - np.timedelta64(24, "h"), "left")
    return backlog, last_24h


def build_creation(events: pd.DataFrame, fact: pd.DataFrame) -> pd.DataFrame:
    first = _first_events(events)
    df = pd.DataFrame(index=first.index)
    df["opened_at"] = first["opened_at"]
    for col in ["category", "subcategory", "u_symptom", "location", "contact_type"]:
        df[col] = first[col].fillna("Unknown").astype(str)
    df["initial_assignment_group"] = first["assignment_group"].fillna("Unassigned").astype(str)
    for col in ["priority", "impact", "urgency"]:
        df[col] = first[col].astype(float)
    df["knowledge"] = first["knowledge"].astype(float)
    df["u_priority_confirmation"] = first["u_priority_confirmation"].astype(float)
    df["open_hour"] = df["opened_at"].dt.hour
    df["open_weekday"] = df["opened_at"].dt.weekday
    df["is_weekend"] = (df["open_weekday"] >= 5).astype(int)

    backlog, last_24h = _system_load(df["opened_at"], _effective_end(first))
    df["backlog_at_open"] = backlog
    df["opened_last_24h"] = last_24h

    caller = first["caller_id"].fillna("unknown")
    order = df["opened_at"].rank(method="first")
    df["caller_prior_incidents"] = (
        pd.DataFrame({"caller": caller, "order": order})
        .sort_values("order")
        .groupby("caller")
        .cumcount()
        .reindex(df.index)
    )

    df = df.join(fact.set_index("incident_id")[TARGETS])
    return df.reset_index()


def build_inflight(
    events: pd.DataFrame, creation: pd.DataFrame, hours: int = config.SNAPSHOT_HOURS
) -> pd.DataFrame:
    first = _first_events(events)
    snap_time = (first["opened_at"] + pd.Timedelta(hours=hours)).rename("snap_time")
    ended = _effective_end(first)

    ev = events.join(snap_time, on="incident_id")
    seen = ev[ev["sys_updated_at"] <= ev["snap_time"]]
    seen = seen.sort_values(["incident_id", "sys_mod_count", "sys_updated_at"])
    at_snap = seen.groupby("incident_id").last()

    df = creation.set_index("incident_id").copy()
    df["snap_time"] = snap_time
    df["state_at_snapshot"] = at_snap["incident_state"].reindex(df.index).fillna("New")
    df["group_at_snapshot"] = (
        at_snap["assignment_group"].reindex(df.index).fillna(df["initial_assignment_group"])
    ).astype(str)
    df["reassignments_so_far"] = at_snap["reassignment_count"].reindex(df.index).fillna(0)
    df["reopens_so_far"] = at_snap["reopen_count"].reindex(df.index).fillna(0)
    df["updates_so_far"] = at_snap["sys_mod_count"].reindex(df.index).fillna(0)
    df["is_assigned"] = at_snap["assigned_to"].reindex(df.index).notna().astype(int)
    last_update = at_snap["sys_updated_at"].reindex(df.index).fillna(df["opened_at"])
    df["hours_since_last_update"] = (df["snap_time"] - last_update).dt.total_seconds() / 3600
    made_sla_so_far = at_snap["made_sla"].reindex(df.index).fillna(True).astype(bool)

    # Only tickets that are still open and not yet breached are worth scoring.
    still_open = ended.reindex(df.index).isna() | (ended.reindex(df.index) > df["snap_time"])
    eligible = still_open & made_sla_so_far & ~df["state_at_snapshot"].isin(["Resolved", "Closed"])
    df = df[eligible]
    for col in ["reassignments_so_far", "reopens_so_far", "updates_so_far"]:
        df[col] = df[col].astype(float)
    return df.drop(columns="snap_time").reset_index()


def time_split(df: pd.DataFrame, test_start: str = config.TEST_START):
    is_test = df["opened_at"] >= pd.Timestamp(test_start)
    return df[~is_test].copy(), df[is_test].copy()


def run(events: pd.DataFrame, fact: pd.DataFrame) -> dict[str, pd.DataFrame]:
    config.ensure_dirs()
    creation = build_creation(events, fact)
    inflight = build_inflight(events, creation)
    creation.to_parquet(config.PROCESSED_DIR / "features_creation.parquet", index=False)
    inflight.to_parquet(config.PROCESSED_DIR / "features_inflight.parquet", index=False)
    log.info("creation features: %d rows | inflight (%dh) features: %d rows",
             len(creation), config.SNAPSHOT_HOURS, len(inflight))
    return {"creation": creation, "inflight": inflight}
