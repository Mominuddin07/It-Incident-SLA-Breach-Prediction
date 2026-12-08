# Power BI Dashboard

> **Built version:** screenshots of the finished report are in [`screenshots/`](screenshots/).
> Measures used: Total Incidents, SLA Compliance, Breach Rate, Reopen Rate, Reassigned Rate,
> Median Resolution (h), Test Tickets, Test Breach Rate, High Risk Tickets.
>
> **On a Mac?** Use Power BI on the web with the single Excel file
> `data/incidentiq_powerbi.xlsx`. Step-by-step: [POWERBI_WEB.md](POWERBI_WEB.md).
> The instructions below are for Power BI Desktop (Windows) with the CSVs.

`python -m incidentiq.pipeline` writes the dashboard's data to `dashboard/data/`.
Build the report in Power BI Desktop (Windows) from these files, or point Power BI at
the PostgreSQL database instead. Save the result as `dashboard/incidentiq.pbix`.

| file | rows | grain |
|---|---|---|
| `fact_incidents.csv` | 24,918 | incident |
| `dim_category.csv` | 362 | category × subcategory |
| `dim_assignment_group.csv` | 79 | group |
| `predictions_test_period.csv` | 4,985 | test-period incident with out-of-sample scores |
| `model_metrics.csv` | long format | task × snapshot × model × metric |

## Model

- `fact_incidents[category_id]` → `dim_category[category_id]` (many-to-one)
- `fact_incidents[assignment_group_id]` → `dim_assignment_group[assignment_group_id]`
- `predictions_test_period[incident_id]` → `fact_incidents[incident_id]` (one-to-one)
- Add a date table and mark it; relate it to `fact_incidents[opened_at]`.

## Measures (DAX)

```DAX
Total Incidents   = COUNTROWS(fact_incidents)
SLA Compliance %  = DIVIDE(CALCULATE([Total Incidents], fact_incidents[made_sla] = TRUE()), [Total Incidents])
SLA Breaches      = CALCULATE([Total Incidents], fact_incidents[sla_breached] = TRUE())
Median Resolution (h) = MEDIAN(fact_incidents[resolution_hours])
Reopen Rate %     = DIVIDE(CALCULATE([Total Incidents], fact_incidents[reopen_count] > 0), [Total Incidents])
Reassigned %      = DIVIDE(CALCULATE([Total Incidents], fact_incidents[reassignment_count] > 0), [Total Incidents])
High-Risk Tickets = CALCULATE(COUNTROWS(predictions_test_period), predictions_test_period[predicted_risk] = "high")
Actual Breach % in Band = AVERAGEX(predictions_test_period, IF(predictions_test_period[sla_breached], 1, 0))
```

## Pages

1. **IT Operations Overview**: cards for Total Incidents, SLA Compliance % (63.4%),
   Median Resolution (22.1 h), Reopen Rate (1.1%); weekly incidents line; incidents by
   priority; top categories bar; SLA compliance trend by week.
2. **Resolution Analysis**: median resolution by category (≥200 incidents); by
   priority; reassignment bucket vs median resolution; weekday × hour intake heatmap.
3. **SLA Analytics**: met vs missed donut; breach % by priority (Critical 98%,
   High 99.5%, Moderate 35%, Low 16%); breach % by category and by assignment group;
   monthly breach trend showing the March → April drop.
4. **Predictive Analytics** (test period only): high-risk ticket count; risk band vs
   actual breach % (34.1 / 13.2 / 3.6); predicted vs actual resolution scatter (log
   axis); model comparison table from `model_metrics.csv` with the selected model
   highlighted.
