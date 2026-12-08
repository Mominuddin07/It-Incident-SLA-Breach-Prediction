-- IncidentIQ analytical queries (PostgreSQL).
-- Each query backs a section of reports/eda.md or a Power BI page.

-- 1. Operations overview: headline KPIs
SELECT
    COUNT(*)                                                   AS incidents,
    ROUND(100.0 * AVG(made_sla::int), 2)                       AS sla_compliance_pct,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) AS median_resolution_h,
    ROUND(100.0 * AVG((reopen_count > 0)::int), 2)             AS reopen_rate_pct,
    ROUND(100.0 * AVG((reassignment_count > 0)::int), 2)       AS reassigned_pct
FROM fact_incidents;

-- 2. Priority vs resolution time and SLA
SELECT
    priority,
    COUNT(*)                                                       AS incidents,
    ROUND(AVG(resolution_hours), 1)                                AS avg_resolution_h,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours)  AS median_resolution_h,
    ROUND(100.0 * AVG(sla_breached::int), 1)                       AS sla_breach_pct
FROM fact_incidents
GROUP BY priority
ORDER BY priority;

-- 3. Reassignment buckets vs resolution (correlational, not causal)
SELECT
    CASE
        WHEN reassignment_count = 0 THEN '0'
        WHEN reassignment_count = 1 THEN '1'
        WHEN reassignment_count = 2 THEN '2'
        WHEN reassignment_count <= 4 THEN '3-4'
        ELSE '5+'
    END                                                            AS reassignments,
    COUNT(*)                                                       AS incidents,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours)  AS median_resolution_h,
    ROUND(100.0 * AVG(sla_breached::int), 1)                       AS sla_breach_pct
FROM fact_incidents
GROUP BY 1
ORDER BY MIN(reassignment_count);

-- 4. Problem categories: volume, speed, reopen and SLA failure (>= 200 incidents)
SELECT
    c.category,
    COUNT(*)                                                       AS incidents,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.resolution_hours) AS median_resolution_h,
    ROUND(100.0 * AVG((f.reopen_count > 0)::int), 2)               AS reopen_pct,
    ROUND(100.0 * AVG(f.sla_breached::int), 1)                     AS sla_breach_pct
FROM fact_incidents f
JOIN dim_category c USING (category_id)
GROUP BY c.category
HAVING COUNT(*) >= 200
ORDER BY sla_breach_pct DESC;

-- 5. Assignment groups with the worst SLA performance (>= 100 incidents)
SELECT
    g.assignment_group,
    COUNT(*)                                     AS incidents,
    ROUND(100.0 * AVG(f.sla_breached::int), 1)   AS sla_breach_pct,
    ROUND(AVG(f.reassignment_count), 2)          AS avg_reassignments
FROM fact_incidents f
JOIN dim_assignment_group g USING (assignment_group_id)
GROUP BY g.assignment_group
HAVING COUNT(*) >= 100
ORDER BY sla_breach_pct DESC
LIMIT 15;

-- 6. Weekly intake and SLA trend
SELECT
    DATE_TRUNC('week', opened_at)                AS week,
    COUNT(*)                                     AS incidents,
    ROUND(100.0 * AVG(made_sla::int), 1)         AS sla_compliance_pct
FROM fact_incidents
WHERE opened_at < '2016-06-01'
GROUP BY 1
ORDER BY 1;

-- 7. Intake heatmap: weekday x hour
SELECT
    EXTRACT(ISODOW FROM opened_at) AS weekday,
    EXTRACT(HOUR FROM opened_at)   AS hour,
    COUNT(*)                       AS incidents
FROM fact_incidents
GROUP BY 1, 2
ORDER BY 1, 2;

-- 8. Time spent per state (event log): median minutes before the next state change
WITH ordered AS (
    SELECT
        incident_id,
        state,
        event_at,
        LEAD(event_at) OVER (PARTITION BY incident_id ORDER BY sys_mod_count, event_at) AS next_at
    FROM incident_events
)
SELECT
    state,
    COUNT(*)                                                                     AS transitions,
    PERCENTILE_CONT(0.5) WITHIN GROUP (
        ORDER BY EXTRACT(EPOCH FROM (next_at - event_at)) / 60.0)                 AS median_minutes
FROM ordered
WHERE next_at IS NOT NULL
GROUP BY state
ORDER BY transitions DESC;

-- 9. Ping-pong tickets: incidents that returned to a group they had already left
WITH g AS (
    SELECT
        incident_id,
        assignment_group,
        LAG(assignment_group) OVER (PARTITION BY incident_id ORDER BY sys_mod_count) AS prev_group
    FROM incident_events
    WHERE assignment_group IS NOT NULL
),
changes AS (
    SELECT incident_id, assignment_group
    FROM g
    WHERE prev_group IS DISTINCT FROM assignment_group
)
SELECT
    COUNT(DISTINCT incident_id) AS ping_pong_incidents
FROM (
    SELECT incident_id, assignment_group, COUNT(*) AS visits
    FROM changes
    GROUP BY incident_id, assignment_group
    HAVING COUNT(*) > 1
) t;
