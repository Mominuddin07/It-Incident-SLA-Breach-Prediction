# Data Quality Report

- Events: **141,712**  |  Incidents: **24,918**
- Schema valid: **True** (0 failure groups)
- Duplicate events: 0
- Events where resolved_at < opened_at: 0
- Events where closed_at < opened_at: 0
- Incidents with no resolved_at: 1556
- Resolution-time outliers (> p99 = 2843.4 h): 234

## Missing values (% of events, columns with any)

| column | missing % |
|---|---|
| caused_by | 99.98 |
| vendor | 99.83 |
| cmdb_ci | 99.69 |
| rfc | 99.30 |
| problem_id | 98.38 |
| sys_created_by | 37.45 |
| sys_created_at | 37.45 |
| u_symptom | 23.26 |
| assigned_to | 19.40 |
| assignment_group | 10.03 |
| opened_by | 3.41 |
| resolved_at | 2.22 |
| closed_code | 0.50 |
| resolved_by | 0.16 |
| subcategory | 0.08 |
| category | 0.06 |
| location | 0.05 |
| caller_id | 0.02 |

## Notes

- resolved_at / closed_at are populated on every event of an incident, including the initial 'New' event. They describe the final outcome, so they are excluded from all model features (leakage).
- made_sla starts True on every incident and flips to False once the SLA is breached; the label is taken from the final event.
