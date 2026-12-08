# Build the dashboard in Power BI (web, works on a Mac)

Uses **one file**: `dashboard/data/incidentiq_powerbi.xlsx` (made by the pipeline).

| sheet | rows | used for |
|---|---|---|
| `Incidents` | 24,918 | Pages 1–3 |
| `Predictions` | 4,985 | Page 4 (test-period tickets the model never saw) |
| `ModelMetrics` | 104 | Page 4 (model comparison) |

Every sheet is self-contained, so **no relationships and no DAX are needed**.
Helper columns are already in the file:

- `met_flag` / `breached_flag` / `reopened_flag` / `reassigned_flag` are 1/0, so their
  **Average** is a rate (for example, average of `met_flag` = SLA compliance)
- `priority_label`, `month`, `week_start`, `weekday` (+ `weekday_num` for sorting), `hour`,
  `reassign_bucket`, `sla_status`, and `main_period` (True for Mar–May 2016, 98.9% of tickets)

> Power BI's menus change from time to time. If a button below has a slightly different
> name, look for the closest match.

---

## Part A — Upload the data (5 min)

1. Go to **app.powerbi.com** and sign in with your work or school Microsoft account.
2. Left sidebar → **My workspace**.
3. Click **Upload** → **Browse** and choose `incidentiq_powerbi.xlsx`.
   - Alternative: left sidebar **Create** → **Excel** → upload the file.
4. Power BI creates a **semantic model** called `incidentiq_powerbi`.
5. In My workspace, hover over that semantic model → **⋯ (More options)** → **Create report**.
6. An empty report canvas opens. On the right is the **Data** pane, listing the three sheets
   as tables. Expand **Incidents** to see its columns.

**Optional (nicer numbers):** if your workspace offers **Open data model** on the semantic
model, select `met_flag`, `breached_flag`, `reopened_flag` and `reassigned_flag` and set
**Format → Percentage**. Otherwise rates show as decimals (0.63 = 63%), which is fine.

### How to make any visual (same every time)

1. Click an empty spot on the canvas.
2. In **Visualizations**, click the chart type.
3. Drag columns from **Data** into the visual's fields (X-axis, Y-axis, Values…).
4. To change Sum → Average/Median/Count: click the **▾** next to the field in the
   visual's field well and pick the aggregation.
5. To filter one visual: select it → **Filters** pane → *Filters on this visual*.
6. To rename a title: select the visual → **Format** (paintbrush) → **Title**.

---

## Page 1 — IT Operations Overview

Rename the page tab (bottom) to **Overview**.

**5 Cards** (Visualizations → *Card*), one field each:

| title | field | aggregation |
|---|---|---|
| Total incidents | `incident_id` | Count |
| SLA compliance | `met_flag` | Average (expect 0.634) |
| Median resolution (h) | `resolution_hours` | Median (expect 22.1) |
| Reassigned at least once | `reassigned_flag` | Average (0.456) |
| Reopen rate | `reopened_flag` | Average (0.011) |

**Incidents per week:** *Clustered column chart*
- X-axis `week_start` (click ▾ → choose `week_start`, not Date Hierarchy)
- Y-axis `incident_id` → Count
- Visual filter: `main_period` = True

**SLA compliance per week:** *Line chart*
- X-axis `week_start` (not hierarchy) · Y-axis `met_flag` → Average · filter `main_period` = True

**Breach rate by priority:** *Clustered bar chart*
- Y-axis `priority_label` · X-axis `breached_flag` → Average
- Sort: ⋯ on the visual → **Sort axis** → `priority_label` ascending

**Top 10 categories:** *Clustered bar chart*
- Y-axis `category` · X-axis `incident_id` → Count
- Visual filter on `category` → Filter type **Top N** → Top **10** by `incident_id` (Count) → Apply

## Page 2 — Resolution Analysis

Add a page (**+** at the bottom), name it **Resolution**.

**Median resolution by reassignments:** *Clustered column chart*
- X-axis `reassign_bucket` · Y-axis `resolution_hours` → Median
- Sort axis → `reassign_bucket` ascending (0, 1, 2, 3-4, 5+)
- Add a *Text box* under it: "Correlation, not causation: harder tickets are both reassigned
  more and slower."

**Slowest categories:** *Clustered bar chart*
- Y-axis `category` · X-axis `resolution_hours` → Median
- Visual filter on `category`: Top N → **12** by `resolution_hours` (Median)
- Add filter `incident_id` (Count) **is greater than or equal to 200**, so tiny categories don't dominate

**Arrival heatmap:** *Matrix*
- Rows `weekday` · Columns `hour` · Values `incident_id` → Count
- Sort rows by weekday: if the semantic model can be edited, set `weekday` → *Sort by column*
  `weekday_num`; otherwise use `weekday_num` as Rows instead
- Format → **Cell elements** → **Background color** ON (white → blue)

## Page 3 — SLA Analytics

New page **SLA**.

**Met vs missed:** *Donut chart*
- Legend `sla_status` · Values `incident_id` → Count (expect 15,803 met, 9,115 missed)

**Breach rate by month:** *Clustered column chart*
- X-axis `month` · Y-axis `breached_flag` → Average · filter `main_period` = True
- Text box: "Breach rate fell from ~60% (March) to ~23% (April–May): the reason the models use a time-based split."

**Worst assignment groups:** *Clustered bar chart*
- Y-axis `assignment_group` · X-axis `breached_flag` → Average
- Filters: `incident_id` Count ≥ 100, then Top N 10 by `breached_flag` (Average)

**Breach rate by category:** *Clustered bar chart*
- Y-axis `category` · X-axis `breached_flag` → Average
- Filters: `incident_id` Count ≥ 200, Top N 12 by `breached_flag` (Average)

## Page 4 — Predictive Analytics

New page **Predictive**. Use the **Predictions** and **ModelMetrics** tables.

**Cards (Predictions):**
- Test-period tickets: `incident_id` → Count (4,985)
- Actual breach rate: `breached_flag` → Average (0.230)
- High-risk tickets: `incident_id` → Count, visual filter `predicted_risk` = high (2,849)

**Actual breach rate by risk band:** *Clustered column chart*
- X-axis `predicted_risk` · Y-axis `breached_flag` → Average
- Sort axis by `risk_order` (or edit Sort axis → ascending), so the order is low → medium → high
- Expect **0.036 → 0.132 → 0.341**. Higher predicted risk really does breach more.

**Model comparison:** *Matrix* (ModelMetrics)
- Rows `model` · Columns `metric` · Values `value` → Sum
- Visual filters: `task` = sla · `snapshot` = creation ·
  `metric` = roc_auc, pr_auc, precision, recall, f1

**Highest-risk tickets:** *Table* (Predictions)
- Columns: `incident_id`, `opened_at`, `priority`, `category`, `assignment_group`,
  `predicted_breach_probability`, `predicted_resolution_hours`, `sla_breached`
- Visual filter on `incident_id`: Top N **15** by `predicted_breach_probability` (Max)
- Sort by `predicted_breach_probability` descending

---

## Part C — Finish

1. Top-left **File → Save**, name it `IncidentIQ Dashboard`.
2. Take a screenshot of each page and save them as `dashboard/screenshots/overview.png`,
   `resolution.png`, `sla.png`, `predictive.png`. These go in the README for recruiters.
3. Optional: **File → Download this file** saves a `.pbix` into `dashboard/` (if your
   license allows).

**Check your numbers:** compliance 0.634, median 22.1 h, Critical breach 0.982, High 0.995,
Moderate 0.355, Low 0.159. If a number is different, the aggregation is probably Sum instead
of Average/Median.
