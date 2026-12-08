"""Data-pipeline tests: schema, quality rules, star schema, leakage guards."""

from __future__ import annotations

import pandas as pd
import pytest

from incidentiq.features import build_features as bf
from incidentiq.preprocessing import transform
from incidentiq.validation import schema

LEAKY = {"resolved_at", "closed_at", "closed_code", "resolved_by", "reassignment_count",
         "reopen_count", "sys_mod_count", "made_sla", "knowledge", "resolution_hours",
         "sla_breached", "incident_state"}


def test_required_columns_exist(events):
    assert set(schema.EVENT_SCHEMA.columns) <= set(events.columns)


def test_schema_validates(events):
    assert schema.validate(events).schema_valid


def test_priority_is_valid(events):
    assert events["priority"].isin([1, 2, 3, 4]).all()


def test_opened_before_resolved(events):
    has = events["resolved_at"].notna()
    assert (events.loc[has, "opened_at"] <= events.loc[has, "resolved_at"]).all()


def test_no_duplicate_incident_events(events):
    assert not events.duplicated(["incident_id", "sys_mod_count", "sys_updated_at"]).any()


def test_schema_catches_bad_priority(events):
    bad = events.copy()
    bad.loc[bad.index[0], "priority"] = 9
    report = schema.validate(bad)
    assert not report.schema_valid
    assert any(f["column"] == "priority" for f in report.schema_failures)


def test_missing_marker_is_parsed_as_null(events):
    assert events["cmdb_ci"].isna().all()


def test_fact_is_one_row_per_incident(events):
    cats, groups = transform.build_dimensions(events)
    fact = transform.build_fact(events, cats, groups)
    assert fact["incident_id"].is_unique
    assert len(fact) == events["incident_id"].nunique()
    assert fact["category_id"].notna().all() and fact["assignment_group_id"].notna().all()


def test_sla_label_uses_final_event(events):
    cats, groups = transform.build_dimensions(events)
    fact = transform.build_fact(events, cats, groups).set_index("incident_id")
    last = events.groupby("incident_id")["made_sla"].last()
    assert (fact["sla_breached"] == ~last.reindex(fact.index)).all()


@pytest.fixture(scope="module")
def features(events):
    cats, groups = transform.build_dimensions(events)
    fact = transform.build_fact(events, cats, groups)
    creation = bf.build_creation(events, fact)
    return creation, bf.build_inflight(events, creation)


def test_no_leaky_columns_in_feature_lists():
    for cols in (bf.CREATION_CATEGORICAL + bf.CREATION_NUMERIC,
                 bf.INFLIGHT_CATEGORICAL + bf.INFLIGHT_NUMERIC):
        assert not LEAKY & set(cols), LEAKY & set(cols)


def test_system_load_only_uses_the_past():
    opened = pd.Series(pd.to_datetime(["2016-03-01 10:00", "2016-03-01 11:00",
                                       "2016-03-01 12:00"]))
    ended = pd.Series(pd.to_datetime(["2016-03-01 11:30", "2016-03-02 00:00",
                                      "2016-03-02 00:00"]))
    backlog, last24 = bf._system_load(opened, ended)
    assert list(backlog) == [0, 1, 1]  # 3rd ticket: #1 has closed, #2 still open
    assert list(last24) == [0, 1, 2]


def test_inflight_excludes_resolved_and_breached(features, events):
    _, inflight = features
    first = events.groupby("incident_id").first()
    snap = first["opened_at"] + pd.Timedelta(hours=bf.config.SNAPSHOT_HOURS)
    ids = inflight["incident_id"]
    assert (first.loc[ids, "resolved_at"] > snap.loc[ids]).all()
    assert not inflight["state_at_snapshot"].isin(["Resolved", "Closed"]).any()


def test_inflight_history_never_exceeds_final(features, events):
    _, inflight = features
    final = events.groupby("incident_id")["sys_mod_count"].max()
    merged = inflight.set_index("incident_id")["updates_so_far"]
    assert (merged <= final.reindex(merged.index)).all()


def test_time_split_is_disjoint_in_time(features):
    creation, _ = features
    train, test = bf.time_split(creation, "2016-05-01")
    assert train["opened_at"].max() < test["opened_at"].min()
