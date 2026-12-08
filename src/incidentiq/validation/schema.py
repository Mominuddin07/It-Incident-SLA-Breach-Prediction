"""Stage 2 - data-quality validation.

Two layers:
* a Pandera schema with hard checks (types, allowed values, required columns)
* soft checks that are reported, not enforced (missingness, timestamp ordering,
  outliers) because real operational data has some of each.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from incidentiq import config

log = logging.getLogger(__name__)

INCIDENT_STATES = [
    "New", "Active", "Awaiting User Info", "Awaiting Problem", "Awaiting Vendor",
    "Awaiting Evidence", "Resolved", "Closed", "-100",
]
CONTACT_TYPES = ["phone", "self_service", "email", "ivr", "direct_opening"]

EVENT_SCHEMA = pa.DataFrameSchema(
    {
        "incident_id": pa.Column("string", pa.Check.str_matches(r"^INC\d+$"), nullable=False),
        "incident_state": pa.Column("string", pa.Check.isin(INCIDENT_STATES)),
        "reassignment_count": pa.Column("Int32", pa.Check.ge(0)),
        "reopen_count": pa.Column("Int32", pa.Check.ge(0)),
        "sys_mod_count": pa.Column("Int32", pa.Check.ge(0)),
        "made_sla": pa.Column("boolean", nullable=False),
        "opened_at": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "sys_updated_at": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "resolved_at": pa.Column("datetime64[ns]", nullable=True, coerce=True),
        "closed_at": pa.Column("datetime64[ns]", nullable=True, coerce=True),
        "contact_type": pa.Column("string", pa.Check.isin(CONTACT_TYPES)),
        "priority": pa.Column("Int8", pa.Check.isin([1, 2, 3, 4])),
        "impact": pa.Column("Int8", pa.Check.isin([1, 2, 3])),
        "urgency": pa.Column("Int8", pa.Check.isin([1, 2, 3])),
        "category": pa.Column("string", nullable=True),
        "assignment_group": pa.Column("string", nullable=True),
    },
    strict=False,
    unique=["incident_id", "sys_mod_count", "sys_updated_at"],
)


@dataclass
class QualityReport:
    n_events: int
    n_incidents: int
    schema_valid: bool
    schema_failures: list[dict] = field(default_factory=list)
    missing_pct: dict[str, float] = field(default_factory=dict)
    duplicate_events: int = 0
    resolved_before_opened: int = 0
    closed_before_opened: int = 0
    incidents_without_resolution: int = 0
    resolution_hours_outliers: int = 0
    resolution_hours_p99: float | None = None
    notes: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        lines = [
            "# Data Quality Report",
            "",
            f"- Events: **{self.n_events:,}**  |  Incidents: **{self.n_incidents:,}**",
            f"- Schema valid: **{self.schema_valid}** ({len(self.schema_failures)} failure groups)",
            f"- Duplicate events: {self.duplicate_events}",
            f"- Events where resolved_at < opened_at: {self.resolved_before_opened}",
            f"- Events where closed_at < opened_at: {self.closed_before_opened}",
            f"- Incidents with no resolved_at: {self.incidents_without_resolution}",
            f"- Resolution-time outliers (> p99 = {self.resolution_hours_p99:.1f} h): "
            f"{self.resolution_hours_outliers}",
            "",
            "## Missing values (% of events, columns with any)",
            "",
            "| column | missing % |",
            "|---|---|",
        ]
        lines += [f"| {k} | {v:.2f} |" for k, v in self.missing_pct.items()]
        if self.schema_failures:
            lines += ["", "## Schema failures", "", "| column | check | count |", "|---|---|---|"]
            lines += [
                f"| {f['column']} | {f['check']} | {f['count']} |" for f in self.schema_failures
            ]
        if self.notes:
            lines += ["", "## Notes", ""] + [f"- {n}" for n in self.notes]
        return "\n".join(lines) + "\n"


def validate(events: pd.DataFrame) -> QualityReport:
    failures: list[dict] = []
    try:
        EVENT_SCHEMA.validate(events, lazy=True)
        schema_valid = True
    except SchemaErrors as err:
        schema_valid = False
        fc = err.failure_cases
        grouped = fc.groupby(["column", "check"], dropna=False).size().reset_index(name="count")
        failures = [
            {"column": str(r.column), "check": str(r.check), "count": int(r.count)}
            for r in grouped.itertuples()
        ]

    missing = (events.isna().mean() * 100).round(2)
    missing = missing[missing > 0].sort_values(ascending=False).to_dict()

    per_incident = events.drop_duplicates("incident_id")
    res_hours = (per_incident["resolved_at"] - per_incident["opened_at"]).dt.total_seconds() / 3600
    p99 = float(res_hours.quantile(0.99))

    report = QualityReport(
        n_events=len(events),
        n_incidents=events["incident_id"].nunique(),
        schema_valid=schema_valid,
        schema_failures=failures,
        missing_pct=missing,
        duplicate_events=int(
            events.duplicated(["incident_id", "sys_mod_count", "sys_updated_at"]).sum()
        ),
        resolved_before_opened=int((events["resolved_at"] < events["opened_at"]).sum()),
        closed_before_opened=int((events["closed_at"] < events["opened_at"]).sum()),
        incidents_without_resolution=int(per_incident["resolved_at"].isna().sum()),
        resolution_hours_outliers=int((res_hours > p99).sum()),
        resolution_hours_p99=p99,
    )
    report.notes.append(
        "resolved_at / closed_at are populated on every event of an incident, including "
        "the initial 'New' event. They describe the final outcome, so they are excluded "
        "from all model features (leakage)."
    )
    report.notes.append(
        "made_sla starts True on every incident and flips to False once the SLA is "
        "breached; the label is taken from the final event."
    )
    return report


def run(events: pd.DataFrame) -> QualityReport:
    config.ensure_dirs()
    report = validate(events)
    (config.REPORTS_DIR / "data_quality.md").write_text(report.to_markdown())
    (config.REPORTS_DIR / "data_quality.json").write_text(json.dumps(asdict(report), indent=2))
    log.info("Data quality: schema_valid=%s, failures=%d", report.schema_valid,
             len(report.schema_failures))
    return report
