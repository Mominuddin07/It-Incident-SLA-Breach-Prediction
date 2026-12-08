# Model Card — IncidentIQ SLA-Breach and Resolution-Time Models

## Purpose

Decision support for an IT service desk: flag newly opened incidents likely to
miss their SLA, and give a rough resolution-time estimate for planning. These models
are **not** meant to auto-close, auto-route or deprioritise tickets.

## Models

| artifact | task | snapshot | algorithm (selected on validation) |
|---|---|---|---|
| `sla_creation.joblib` | P(SLA breach) | at ticket creation | XGBoost |
| `sla_inflight.joblib` | P(SLA breach) | 2 h after opening, still open and not yet breached | XGBoost |
| `resolution_creation.joblib` | hours to resolve | at ticket creation | Random forest on log1p(hours) |
| `resolution_inflight.joblib` | hours to resolve | 2 h after opening | Random forest on log1p(hours) |

Candidates for each task: a naive baseline, a linear model, a random forest and XGBoost.
Categorical features are one-hot encoded; levels with fewer than 20 rows are pooled
as "infrequent", so unseen levels at inference are handled.

## Training data

UCI *Incident management process enriched event log*: an anonymized ServiceNow
instance, 141,712 events covering 24,918 incidents (CC BY 4.0). 98.9% of incidents
were opened between March and May 2016.

**Split (time-based):** train on incidents opened before 2016-05-11 (latest 15% of
that period held out as validation for model selection and threshold tuning); test
on incidents opened on/after 2016-05-11 (4,985 incidents).

## Labels

- `sla_breached` = NOT `made_sla` on the incident's **final** event. In this log
  `made_sla` starts True and flips to False once the SLA is missed.
- `resolution_hours` = `resolved_at − opened_at`; 1,556 incidents without
  `resolved_at` are excluded from regression.

## Features

**Creation snapshot:** priority, impact, urgency, category, subcategory, symptom,
location, contact channel, initial assignment group, priority-confirmation flag, hour,
weekday, weekend flag, open backlog at intake, tickets opened in the prior 24 h,
the caller's number of prior incidents.

**In-flight snapshot** adds: state at 2 h, current group, reassignments, reopens and
updates so far, whether someone is assigned, and hours since the last update.

## Data-leakage prevention

| risk | handling |
|---|---|
| `resolved_at`, `closed_at` are copied onto every event, even the first | never used as features |
| `closed_code`, `resolved_by` describe the outcome | never used |
| final `reassignment_count` / `reopen_count` / `sys_mod_count` | only "so far" values up to the snapshot time |
| `made_sla` is the label | in-flight set keeps only tickets not yet breached at 2 h |
| system-load features could peek ahead | computed only from tickets opened earlier; unit-tested |
| `knowledge` ("KB article used to resolve") is ambiguous | excluded; ablation shows ROC-AUC 0.747 → 0.804 if included |
| random split mixes future and past | time-based split |

`tests/test_pipeline.py` asserts that no outcome column appears in any feature list.

## Evaluation (test period)

**SLA breach, creation:** ROC-AUC 0.747, PR-AUC 0.464 (vs 0.230 base rate), recall
0.847, precision 0.341, F1 0.486 at threshold 0.29 (tuned for F1 on validation).
On test tickets the risk bands are monotone: actual breach rate 3.6% / 13.2% / 34.1%
for low / medium / high.

**SLA breach, in-flight:** ROC-AUC 0.681, PR-AUC 0.609 (vs 0.435 base rate), recall
0.874, F1 0.651. This population is harder: every ticket has already survived 2 hours.

**Resolution time, creation:** MAE 123.3 h, median absolute error 21.3 h,
R² on log-hours 0.25 (baseline: 137.0 h / 25.0 h / −0.15).

Full tables: `reports/model_results.md`.

## Known limitations

- **Drift.** The breach rate fell from 60% (March 2016) to about 23% (April–May).
  The validation-selected model (XGBoost) scored below the random forest on test
  (ROC-AUC 0.747 vs 0.791). The selection was left unchanged to avoid tuning on the
  test set. In production the model should be retrained on a rolling window and
  monitored for calibration.
- **Selection bias.** The log contains only incidents that were eventually closed.
- **Short horizon.** Effectively three months of data; seasonality cannot be learned.
- **Anonymized categories** ("Category 26") limit interpretability.
- **Resolution time is mostly unpredictable at intake** (R² on raw hours ≈ 0.10).
  Treat the estimate as a rough median, not a deadline.
- **Precision is modest.** At the chosen threshold, about two of every three "high"
  flags at creation do not breach. That suits triage and review, not automatic action.

## Fairness and responsible use

Features describe tickets, not people. Caller, opener and resolver IDs are not used,
except as an anonymous count of the caller's prior tickets. Assignment group and
location are used. A model that predicts higher risk for some groups can reflect
under-resourcing, not team quality. It **must not be used to evaluate individual
staff or teams**. Use it to spot where help is needed.

## Reproducibility

`python -m incidentiq.pipeline` regenerates every artifact and report from the
public dataset. Random seeds are fixed (`RANDOM_STATE = 42`); repeated runs on the same machine
produce identical metrics. Across platforms, results move slightly: the Docker image
(Linux, Python 3.12) gave creation-time SLA ROC-AUC 0.746 instead of 0.747, and chose
XGBoost over random forest for resolution time (test MAE 124.5 h vs 123.3 h), because
tree libraries round floating-point numbers slightly differently on each platform. The
numbers in this repository come from the local macOS run.
