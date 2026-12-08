# Architecture

```
            UCI ServiceNow event log (46 MB CSV)
                          │
                          ▼
            ingestion/ingest.py ── events.parquet
                          │
                          ▼
            validation/schema.py ── reports/data_quality.{md,json}
                          │  (pipeline stops if the hard schema fails)
                          ▼
            preprocessing/transform.py
              ├── incident_events      (event grain)
              ├── fact_incidents       (incident grain)
              ├── dim_category
              └── dim_assignment_group
                          │
                          ▼
            db/load.py ──► PostgreSQL  (SQLite when DATABASE_URL is unset)
                          │
        ┌─────────────────┼──────────────────────────┐
        ▼                 ▼                          ▼
  sql/analytics.sql   features/build_features.py   reporting/
  (ad-hoc analysis)     creation  |  in-flight      eda.md, figures,
                          │                         Power BI CSVs
                          ▼
            models/train_sla.py, train_resolution.py, ablation.py
                          │
                          ▼
            artifacts/*.joblib + reports/metrics_*.json
                          │
                          ▼
            api/main.py (FastAPI) ── Docker image
```

## Design decisions

| decision | why |
|---|---|
| Parquet between stages | Typed, fast, and lets each stage be rerun alone |
| Star schema, not one wide table | Event grain and incident grain answer different questions; dims keep labels consistent |
| SQLite fallback | `python -m incidentiq.pipeline` works with zero infrastructure; Postgres via `DATABASE_URL` |
| Pandera instead of Great Expectations | A dozen rules on one table don't need a large framework |
| Two snapshots | Mirrors when a desk would actually score a ticket: at intake, and after triage |
| Time-based split | The data drifts; random splits would overstate quality |
| Models as sklearn Pipelines | Preprocessing travels with the model, so training and serving are identical |
| No Spark, Kafka or Airflow | 142K rows fit in memory; a single 45-second batch job is the right size |

## AWS deployment (target)

```
S3  (raw + processed data, reports)
 │
 ├── ECS scheduled task / Lambda container ── runs `incidentiq.pipeline` nightly
 │          │
 │          └──► RDS PostgreSQL (analytics DB)  ◄── Power BI gateway
 │
 └── artifacts/*.joblib
            │
ECR image ──► App Runner (FastAPI) ── CloudWatch logs and alarms on /health
```

- One image (the `Dockerfile`) serves both roles: the default command runs the API,
  and `python -m incidentiq.pipeline` runs the batch job.
- `DATABASE_URL` comes from Secrets Manager; `INCIDENTIQ_ARTIFACTS` points at a
  mounted or synced artifact path.
- Not deployed as part of this repository. The container is the deployment unit;
  `docker-compose.yml` reproduces the same topology locally.
