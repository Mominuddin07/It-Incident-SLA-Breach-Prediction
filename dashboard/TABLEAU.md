# Build the dashboard in Tableau Public (Mac)

Tableau Public is free and runs natively on macOS. Publishing gives you a public link for
your resume and README. The data is already public (UCI, CC BY 4.0), so that's fine.

**Data file:** `dashboard/data/incidentiq_powerbi.xlsx` (it works for Tableau too)

| sheet | rows | used for |
|---|---|---|
| `Incidents` | 24,918 | Overview, Resolution, SLA |
| `Predictions` | 4,985 | Predictive (test-period tickets the model never saw) |
| `ModelMetrics` | 104 | Predictive (model comparison) |

Helper columns are already in the file. `met_flag`, `breached_flag`, `reopened_flag` and
`reassigned_flag` are 1/0, so **AVG** of them is a rate. `priority_label`, `month`,
`week_start`, `weekday` / `weekday_num`, `hour`, `reassign_bucket`, `sla_status` and
`main_period` (True = Mar–May 2016, 98.9% of tickets) are ready to drag.

---

## Part A — Connect the data (3 min)

1. Open Tableau Public → **Connect → To a File → Microsoft Excel** → choose `incidentiq_powerbi.xlsx`.
2. Drag the **Incidents** sheet onto the canvas ("Drag tables here").
3. Click **Sheet 1** (bottom left) to start building.
4. Add the other two tables as **separate data sources**, so no joins are needed:
   **Data menu → New Data Source → Microsoft Excel** → same file → drag **Predictions**.
   Repeat for **ModelMetrics**.

The Data pane (left) shows **Dimensions** (blue, text/dates) and **Measures** (green, numbers).
The data source you click at the top of the Data pane is the one each sheet uses.

### Basic moves (used everywhere)

- **Drag** a field to the **Columns** or **Rows** shelf, or onto **Color / Label / Tooltip** on the Marks card
- **Change aggregation:** right-click a green pill → **Measure → Average / Median / Count**
- **Exact dates:** right-click a date pill → **Exact Date** (then **Discrete** for bars)
- **Sort:** the sort icons in the toolbar, or right-click a pill → **Sort**
- **Filter:** drag a field to **Filters**
- **Show as %:** right-click a pill → **Format → Numbers → Percentage**
- **Rename a sheet:** double-click its tab

### Calculated fields (Analysis → Create Calculated Field), on the Incidents source

| name | formula |
|---|---|
| `SLA Compliance` | `AVG([met_flag])` |
| `Breach Rate` | `AVG([breached_flag])` |
| `Reopen Rate` | `AVG([reopened_flag])` |
| `Reassigned Rate` | `AVG([reassigned_flag])` |
| `Incidents` | `COUNT([incident_id])` |
| `Median Resolution (h)` | `MEDIAN([resolution_hours])` |

Format the four rates as Percentage (right-click field in Data pane → **Default Properties → Number Format → Percentage**, 1 decimal).

On the **Predictions** source, also create `Breach Rate` = `AVG([breached_flag])`.

---

## Sheet 1 — KPIs

1. Drag `Measure Names` to **Filters** → keep `Incidents`, `SLA Compliance`, `Median Resolution (h)`, `Reassigned Rate`, `Reopen Rate`.
2. Drag `Measure Names` to **Columns**, `Measure Values` to **Text** on the Marks card.
3. Increase font: Marks card **Text → ⋯** → size 20, bold.
4. Expect: 24,918 · 63.4% · 22.1 · 45.6% · 1.1%. Name the sheet **KPIs**.

## Sheet 2 — Incidents per week

- Filter `main_period` = True
- Columns: `week_start` → **Exact Date**, **Discrete**
- Rows: `Incidents`
- Marks: **Bar**. Name: **Weekly volume**

## Sheet 3 — SLA compliance per week

- Filter `main_period` = True
- Columns: `week_start` → Exact Date, **Continuous**
- Rows: `SLA Compliance` · Marks: **Line**. Name: **Weekly compliance**

## Sheet 4 — Breach rate by priority

- Rows: `priority_label` · Columns: `Breach Rate`
- Drag `Breach Rate` to **Label**. Expect Critical 98.2%, High 99.5%, Moderate 35.5%, Low 15.9%
- Name: **Breach by priority**

## Sheet 5 — Top 10 categories

- Rows: `category` · Columns: `Incidents` · sort descending
- Drag `category` to Filters → **Top** tab → By field: Top **10** by `Incidents`
- Name: **Top categories**

## Sheet 6 — Resolution by reassignments

- Columns: `reassign_bucket` (sort ascending: 0, 1, 2, 3-4, 5+) · Rows: `Median Resolution (h)`
- `Median Resolution (h)` on Label. Expect 0.7 · 42.1 · 103.0 · 163.1 · 292.1
- Caption (Worksheet → Show Caption): "Correlation, not causation: harder tickets are both reassigned more and slower."
- Name: **Reassignments**

## Sheet 7 — Arrival heatmap

- Columns: `hour` (Discrete) · Rows: `weekday`, sorted by `weekday_num` (right-click → Sort → Field `weekday_num`, Minimum)
- Marks: **Square** · `Incidents` on **Color** (Edit Colors → Blue)
- Name: **Arrival heatmap**

## Sheet 8 — SLA by month

- Filter `main_period` = True
- Columns: `month` · Rows: `Breach Rate` · Label on. Expect ~60% March, ~23% April/May
- Name: **Breach by month**

## Sheet 9 — Worst assignment groups

- Rows: `assignment_group` · Columns: `Breach Rate` · sort descending
- Filter `assignment_group` → **Condition** tab → By formula: `COUNT([incident_id]) >= 100`
- Then add a Top 10 by `Breach Rate`
- Name: **Worst groups**

## Sheet 10 — Risk-band calibration (Predictions source)

- Columns: `predicted_risk`, sorted by `risk_order` · Rows: `Breach Rate` (Predictions)
- Color: `predicted_risk` → low green, medium amber, high red. Label on
- Expect **3.6% → 13.2% → 34.1%**
- Add a reference line: right-click the axis → **Add Reference Line** → Average (line shows the overall 23%)
- Name: **Risk calibration**

## Sheet 11 — Model comparison (ModelMetrics source)

- Filters: `task` = sla, `snapshot` = creation, `metric` in roc_auc, pr_auc, precision, recall, f1
- Rows: `model` · Columns: `metric` · Text: `value` (SUM), Format 3 decimals
- Name: **Model comparison**

## Sheet 12 — Highest-risk tickets (Predictions source)

- Rows: `incident_id`, `opened_at` (Exact Date, Discrete), `priority`, `category`, `assignment_group`, `sla_breached`
- Text: `predicted_breach_probability` (as Percentage)
- Filter `incident_id` → Top 15 by `predicted_breach_probability` (Max), sort descending
- Name: **Top risk tickets**

---

## Part C — Dashboards (one per page)

**Dashboard → New Dashboard**, Size: **Automatic** (or 1200×900). Drag sheets from the left:

| dashboard | sheets |
|---|---|
| **Overview** | KPIs (top), Weekly volume, Weekly compliance, Breach by priority, Top categories |
| **Resolution** | Reassignments, Arrival heatmap |
| **SLA** | Breach by month, Worst groups, Breach by priority |
| **Predictive** | Risk calibration, Model comparison, Top risk tickets |

Add a **Text** object at the top of each: "IncidentIQ — IT incident analytics · UCI ServiceNow
event log (24,918 incidents)".

Optional: **Story → New Story** and add the four dashboards as story points for one shareable link.

## Part D — Publish

1. **File → Save to Tableau Public As…** → name **IncidentIQ** → sign in.
2. It opens in your browser at a public URL. Copy it into the README under "Web dashboard".
3. Take a screenshot of each dashboard into `dashboard/screenshots/` for the README.

**Check your numbers:** if a value is way off, the field is probably SUM instead of AVG/MEDIAN.
