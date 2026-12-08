# API Reference

Run with `uvicorn incidentiq.api.main:app` (or `docker compose up`). Interactive docs
are served at `/docs`.

| method | path | description |
|---|---|---|
| GET | `/` | Web dashboard (HTML) |
| GET | `/dashboard/overview`, `/resolution`, `/sla`, `/predictive`, `/options` | JSON behind the dashboard tabs |
| GET | `/health` | Database connectivity and model-artifact presence |
| GET | `/metrics` | Test-set metrics of the selected models |
| GET | `/incidents/summary` | Headline KPIs from `fact_incidents` |
| GET | `/analytics/categories?limit=10&min_incidents=100` | Volume, resolution and breach rate by category |
| GET | `/analytics/priority` | Same, by priority |
| POST | `/predict/sla` | SLA-breach probability and risk band |
| POST | `/predict/resolution` | Estimated resolution hours |
| POST | `/api/v1/incidents/predict` | Both predictions in one call |

## Request body (all POST endpoints)

Only `open_hour` and `open_weekday` are required. Omitted fields take neutral
defaults; omitted load features are imputed with training medians.

```json
{
  "priority": 2,
  "impact": 2,
  "urgency": 2,
  "category": "Category 26",
  "subcategory": "Subcategory 174",
  "u_symptom": "Symptom 491",
  "location": "Location 204",
  "contact_type": "phone",
  "initial_assignment_group": "Group 70",
  "u_priority_confirmation": false,
  "open_hour": 14,
  "open_weekday": 2,
  "backlog_at_open": 120,
  "opened_last_24h": 260,
  "caller_prior_incidents": 1
}
```

Validation: `priority` 1-4, `impact`/`urgency` 1-3, `open_hour` 0-23, `open_weekday` 0-6,
and `contact_type` must be one of `phone`, `self_service`, `email`, `ivr`, `direct_opening`.
Invalid input returns **422**. Unseen category values are accepted and treated as
"infrequent".

## Response — `/api/v1/incidents/predict`

```json
{
  "sla_breach_probability": 0.8336,
  "risk": "high",
  "threshold": 0.29,
  "model": "xgboost",
  "estimated_resolution_hours": 8.32
}
```

`risk` is `high` when probability ≥ threshold, `medium` from half the threshold up,
otherwise `low`. The threshold is tuned for F1 on the validation slice.
On test-period tickets the actual breach rates per band were 34.1% / 13.2% / 3.6%.

Returns **503** if model artifacts are missing (run the pipeline first).
