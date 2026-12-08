-- IncidentIQ analytical schema (PostgreSQL).
-- Star schema: one fact table at incident grain, an event table at state-change
-- grain, and two dimensions. Loaded by src/incidentiq/db/load.py.

DROP TABLE IF EXISTS incident_events;
DROP TABLE IF EXISTS fact_incidents;
DROP TABLE IF EXISTS dim_category;
DROP TABLE IF EXISTS dim_assignment_group;

CREATE TABLE dim_category (
    category_id   INTEGER PRIMARY KEY,
    category      TEXT NOT NULL,
    subcategory   TEXT NOT NULL,
    UNIQUE (category, subcategory)
);

CREATE TABLE dim_assignment_group (
    assignment_group_id INTEGER PRIMARY KEY,
    assignment_group    TEXT NOT NULL UNIQUE
);

CREATE TABLE fact_incidents (
    incident_id               TEXT PRIMARY KEY,
    opened_at                 TIMESTAMP NOT NULL,
    resolved_at               TIMESTAMP,
    closed_at                 TIMESTAMP,
    priority                  SMALLINT CHECK (priority BETWEEN 1 AND 4),
    impact                    SMALLINT CHECK (impact BETWEEN 1 AND 3),
    urgency                   SMALLINT CHECK (urgency BETWEEN 1 AND 3),
    initial_priority          SMALLINT,
    contact_type              TEXT,
    location                  TEXT,
    category                  TEXT,
    subcategory               TEXT,
    assignment_group          TEXT,
    initial_assignment_group  TEXT,
    reassignment_count        INTEGER CHECK (reassignment_count >= 0),
    reopen_count              INTEGER CHECK (reopen_count >= 0),
    update_count              INTEGER,
    event_count               INTEGER,
    knowledge                 BOOLEAN,
    closed_code               TEXT,
    made_sla                  BOOLEAN NOT NULL,
    sla_breached              BOOLEAN NOT NULL,
    resolution_hours          NUMERIC(10, 3),
    category_id               INTEGER REFERENCES dim_category (category_id),
    assignment_group_id       INTEGER REFERENCES dim_assignment_group (assignment_group_id),
    CHECK (resolved_at IS NULL OR resolved_at >= opened_at)
);

CREATE TABLE incident_events (
    incident_id         TEXT NOT NULL REFERENCES fact_incidents (incident_id),
    sys_mod_count       INTEGER NOT NULL,
    event_at            TIMESTAMP NOT NULL,
    state               TEXT NOT NULL,
    active              BOOLEAN,
    assignment_group    TEXT,
    assigned_to         TEXT,
    reassignment_count  INTEGER,
    reopen_count        INTEGER,
    made_sla            BOOLEAN,
    priority            SMALLINT,
    PRIMARY KEY (incident_id, sys_mod_count, event_at)
);

CREATE INDEX ix_fact_opened_at ON fact_incidents (opened_at);
CREATE INDEX ix_fact_category ON fact_incidents (category_id);
CREATE INDEX ix_fact_group ON fact_incidents (assignment_group_id);
CREATE INDEX ix_events_incident ON incident_events (incident_id, event_at);
