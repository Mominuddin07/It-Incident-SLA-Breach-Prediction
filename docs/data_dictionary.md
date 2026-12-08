# Data Dictionary

## Source: `incident_event_log.csv` (UCI, 36 columns)

One row per update to an incident. `?` marks a missing value. Missing percentages are
measured on the raw data (`reports/data_quality.md`).

| column | type | description | used as feature? |
|---|---|---|---|
| number | id | Incident ID (`INC0000045`) → `incident_id` | key |
| incident_state | categorical | New, Active, Awaiting *, Resolved, Closed, -100 | in-flight only (state at 2 h) |
| active | bool | Incident still active | no |
| reassignment_count | int | Group/assignee changes so far | in-flight only ("so far") |
| reopen_count | int | Times reopened so far | in-flight only ("so far") |
| sys_mod_count | int | Number of updates so far | in-flight only ("so far") |
| made_sla | bool | SLA still met at this event; flips to False on breach | **label source** |
| caller_id | id | Affected user (anonymized) | count of prior incidents only |
| opened_by, sys_created_by, sys_updated_by | id | Users who touched the ticket | no |
| opened_at | datetime | When the incident was opened | calendar features |
| sys_created_at | datetime | Record creation (37% missing) | no |
| sys_updated_at | datetime | When this event was recorded | snapshot logic |
| contact_type | categorical | phone, self_service, email, ivr, direct_opening | yes |
| location | categorical | Affected location | yes |
| category / subcategory | categorical | First / second-level classification | yes |
| u_symptom | categorical | User-reported symptom (23% missing) | yes |
| cmdb_ci | categorical | Affected configuration item (99.7% missing) | no |
| impact / urgency | ordinal 1-3 | 1 = High | yes |
| priority | ordinal 1-4 | 1 = Critical, derived from impact × urgency | yes |
| assignment_group | categorical | Support group responsible (10% missing) | initial / at 2 h |
| assigned_to | id | Individual assignee (19% missing) | in-flight "is assigned" flag only |
| knowledge | bool | KB document used to resolve | **excluded** (ambiguous timing) |
| u_priority_confirmation | bool | Priority field double-checked | yes (first event) |
| notify | categorical | Notification setting | no |
| problem_id, rfc, vendor, caused_by | id | Linked records (> 98% missing) | no |
| closed_code | categorical | Resolution code | **excluded** (outcome) |
| resolved_by | id | Resolver | **excluded** (outcome) |
| resolved_at | datetime | Resolution time; on every row | **excluded** (outcome) |
| closed_at | datetime | Closure time; on every row | **excluded** (outcome) |

## `fact_incidents` (one row per incident, 24,918 rows)

| column | type | description |
|---|---|---|
| incident_id | text PK | Incident ID |
| opened_at / resolved_at / closed_at | timestamp | Lifecycle timestamps |
| priority, impact, urgency | smallint | Final values |
| initial_priority | smallint | Priority on the first event |
| contact_type, location | text | Intake attributes |
| category, subcategory, category_id | text / FK | Final classification → `dim_category` |
| assignment_group, assignment_group_id | text / FK | Final group → `dim_assignment_group` |
| initial_assignment_group | text | Group on the first event |
| reassignment_count, reopen_count | int | Final counts |
| update_count | int | Final `sys_mod_count` |
| event_count | int | Events recorded for the incident |
| knowledge | bool | Final knowledge flag |
| closed_code | text | Resolution code |
| made_sla | bool | SLA met (final event) |
| sla_breached | bool | NOT made_sla — **classification target** |
| resolution_hours | numeric | resolved_at − opened_at — **regression target** |

## `incident_events` (one row per state change, 141,712 rows)

| column | description |
|---|---|
| incident_id, sys_mod_count, event_at | composite PK |
| state, active | State at this event |
| assignment_group, assigned_to | Ownership at this event |
| reassignment_count, reopen_count, made_sla, priority | Values as of this event |

## Dimensions

- `dim_category` (362 rows): `category_id`, `category`, `subcategory`
- `dim_assignment_group` (79 rows): `assignment_group_id`, `assignment_group`

## Engineered features

| feature | snapshot | definition |
|---|---|---|
| open_hour, open_weekday, is_weekend | both | From `opened_at` |
| backlog_at_open | both | Tickets opened earlier and not yet resolved at this ticket's open time |
| opened_last_24h | both | Tickets opened in the previous 24 h |
| caller_prior_incidents | both | Earlier tickets from the same caller |
| state_at_snapshot | in-flight | State of the last event at or before opened_at + 2 h |
| group_at_snapshot | in-flight | Assignment group at that event |
| reassignments_so_far, reopens_so_far, updates_so_far | in-flight | Counts at that event |
| is_assigned | in-flight | An individual assignee is set |
| hours_since_last_update | in-flight | Snapshot time − last event time |
