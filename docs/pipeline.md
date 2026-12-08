# Pipeline Guide

```bash
python -m incidentiq.pipeline               # all stages (~45 s on a laptop)
python -m incidentiq.pipeline --skip-train  # data stages only (~11 s)
python -m incidentiq.pipeline --skip-db     # skip the database load
```

| # | stage | module | output |
|---|---|---|---|
| 1 | Download (if missing) and ingest | `ingestion/ingest.py` | `data/processed/events.parquet` |
| 2 | Validate | `validation/schema.py` | `reports/data_quality.{md,json}`; exits 1 on schema failure |
| 3 | Transform to star schema | `preprocessing/transform.py` | `fact_incidents`, `incident_events`, dims (parquet) |
| 4 | Load database | `db/load.py` | Tables in `DATABASE_URL` |
| 5 | Build feature snapshots | `features/build_features.py` | `features_creation.parquet`, `features_inflight.parquet` |
| 6 | Train SLA models | `models/train_sla.py` | `artifacts/sla_*.joblib`, `reports/metrics_sla.json` |
| 7 | Train resolution models | `models/train_resolution.py` | `artifacts/resolution_*.joblib`, `reports/metrics_resolution.json` |
| 8 | Knowledge-flag ablation | `models/ablation.py` | `reports/ablation_knowledge.json` |
| 9 | Reports | `reporting/build_reports.py` | `reports/eda.md`, `reports/model_results.md`, figures |
| 10 | Dashboard export | `reporting/export_dashboard.py` | `dashboard/data/*.csv` |

## Configuration (environment variables)

| variable | default | purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/incidentiq.db` | e.g. `postgresql+psycopg2://user:pw@host/db` |
| `INCIDENTIQ_RAW_CSV` | `data/raw/incident_event_log.csv` | Raw input location |
| `INCIDENTIQ_ARTIFACTS` | `artifacts/` | Model output / API input |
| `INCIDENTIQ_TEST_START` | `2016-05-11` | First day of the test period |

## Data-quality rules

**Hard** (Pandera schema; the pipeline stops if any fail): ID format; allowed
values for state, contact type, priority, impact and urgency; non-negative counts;
non-null `opened_at`, `sys_updated_at` and `made_sla`; unique
(incident, update number, timestamp).

**Soft** (reported only): missingness per column, resolved/closed before opened,
incidents without a resolution, resolution-time outliers above p99.

Current result on the real data: schema valid, 0 duplicates, 0 timestamp-order
violations, 1,556 incidents without `resolved_at`, 234 resolution outliers
(> 2,843 h).

## Tests

`pytest` runs 28 tests against a synthetic event log generated in `tests/conftest.py`,
so CI needs neither the download nor a database server. The tests cover required
columns, valid priorities, timestamp order, no duplicate events, schema rejection of
bad values, star-schema grain, the label definition, the absence of outcome columns
from features, point-in-time correctness of load features, in-flight eligibility,
time-split ordering, the metric helpers, model prediction, every API endpoint, and the dashboard endpoints.
