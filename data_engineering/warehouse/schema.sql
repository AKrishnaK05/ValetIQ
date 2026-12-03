CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE IF NOT EXISTS dw.run (
    run_id uuid PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    outcome text NOT NULL CHECK (outcome IN ('running','published','failed')),
    quality jsonb,
    error_type text
);

CREATE TABLE IF NOT EXISTS dw.cursor (
    topic text PRIMARY KEY, silver_rowid bigint NOT NULL, event_id uuid NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.source_topic (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    topic text NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.fact_event (
    event_id uuid PRIMARY KEY,
    source text NOT NULL CHECK (source IN ('operational','synthetic')),
    session_id uuid NOT NULL, business_id uuid NOT NULL,
    event_type text NOT NULL, schema_version integer NOT NULL CHECK (schema_version = 1),
    occurred_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL,
    ingested_at timestamptz NOT NULL,
    topic text NOT NULL, partition_id integer NOT NULL, kafka_offset bigint NOT NULL,
    UNIQUE(topic, partition_id, kafka_offset),
    CHECK (occurred_at <= recorded_at)
);
CREATE INDEX IF NOT EXISTS fact_event_session ON dw.fact_event (source, session_id, event_type);

CREATE TABLE IF NOT EXISTS dw.dim_business (
    business_id uuid PRIMARY KEY, business_name text NOT NULL, business_type text NOT NULL
);
CREATE TABLE IF NOT EXISTS dw.dim_facility (
    facility_id uuid PRIMARY KEY, facility_name text NOT NULL, nominal_capacity integer NOT NULL
        CHECK (nominal_capacity >= 0)
);
CREATE TABLE IF NOT EXISTS dw.dim_space (
    space_id uuid PRIMARY KEY, facility_id uuid NOT NULL REFERENCES dw.dim_facility,
    zone text NOT NULL, vehicle_size text NOT NULL
);
CREATE TABLE IF NOT EXISTS dw.dim_staff (
    valet_id uuid PRIMARY KEY, business_id uuid NOT NULL REFERENCES dw.dim_business,
    availability text NOT NULL, UNIQUE (valet_id, business_id)
);
CREATE TABLE IF NOT EXISTS dw.business_facility (
    business_id uuid REFERENCES dw.dim_business, facility_id uuid REFERENCES dw.dim_facility,
    PRIMARY KEY (business_id, facility_id)
);
CREATE TABLE IF NOT EXISTS dw.fact_session (
    source text NOT NULL CHECK (source IN ('operational','synthetic')),
    session_id uuid NOT NULL, business_id uuid NOT NULL,
    facility_id uuid REFERENCES dw.dim_facility,
    vehicle_size text, status text NOT NULL,
    requested_at timestamptz, received_at timestamptz, parked_at timestamptz,
    retrieval_requested_at timestamptz, ready_at timestamptz, handed_over_at timestamptz,
    PRIMARY KEY (source, session_id), UNIQUE (source, session_id, business_id)
);
CREATE INDEX IF NOT EXISTS fact_session_request ON dw.fact_session (source, business_id, requested_at);
CREATE INDEX IF NOT EXISTS fact_session_retrieval ON dw.fact_session (source, business_id, retrieval_requested_at);

CREATE TABLE IF NOT EXISTS dw.fact_parking (
    assignment_id uuid PRIMARY KEY, session_id uuid NOT NULL, business_id uuid NOT NULL,
    source text NOT NULL DEFAULT 'operational' CHECK (source = 'operational'),
    space_id uuid NOT NULL REFERENCES dw.dim_space,
    facility_id uuid NOT NULL REFERENCES dw.dim_facility,
    assigned_at timestamptz NOT NULL, parked_at timestamptz, released_at timestamptz,
    FOREIGN KEY (source, session_id, business_id) REFERENCES dw.fact_session (source, session_id, business_id),
    CHECK (parked_at >= assigned_at AND (released_at IS NULL OR parked_at <= released_at)),
    CHECK (released_at >= assigned_at)
);
CREATE INDEX IF NOT EXISTS fact_parking_facility_time ON dw.fact_parking (facility_id, assigned_at);
CREATE TABLE IF NOT EXISTS dw.fact_workforce (
    assignment_id uuid PRIMARY KEY, session_id uuid NOT NULL, business_id uuid NOT NULL,
    source text NOT NULL DEFAULT 'operational' CHECK (source = 'operational'),
    valet_id uuid NOT NULL, task_type text NOT NULL, status text NOT NULL,
    assigned_at timestamptz NOT NULL, started_at timestamptz, completed_at timestamptz,
    FOREIGN KEY (source, session_id, business_id) REFERENCES dw.fact_session (source, session_id, business_id),
    FOREIGN KEY (valet_id, business_id) REFERENCES dw.dim_staff (valet_id, business_id),
    CHECK (started_at >= assigned_at), CHECK (completed_at >= coalesce(started_at, assigned_at))
);
CREATE INDEX IF NOT EXISTS fact_workforce_business_time ON dw.fact_workforce (business_id, assigned_at);
CREATE TABLE IF NOT EXISTS dw.fact_review (
    review_id uuid PRIMARY KEY, session_id uuid NOT NULL UNIQUE, business_id uuid NOT NULL,
    source text NOT NULL DEFAULT 'operational' CHECK (source = 'operational'),
    reviewed_at timestamptz NOT NULL,
    overall_rating smallint NOT NULL CHECK (overall_rating BETWEEN 1 AND 5),
    waiting_time_rating smallint NOT NULL CHECK (waiting_time_rating BETWEEN 1 AND 5),
    staff_behavior_rating smallint NOT NULL CHECK (staff_behavior_rating BETWEEN 1 AND 5),
    vehicle_handling_rating smallint NOT NULL CHECK (vehicle_handling_rating BETWEEN 1 AND 5),
    communication_rating smallint NOT NULL CHECK (communication_rating BETWEEN 1 AND 5),
    FOREIGN KEY (source, session_id, business_id) REFERENCES dw.fact_session (source, session_id, business_id)
);
CREATE INDEX IF NOT EXISTS fact_review_business_time ON dw.fact_review (business_id, reviewed_at DESC, review_id DESC);

CREATE TABLE IF NOT EXISTS dw.fact_capacity (
    observed_at timestamptz NOT NULL, facility_id uuid REFERENCES dw.dim_facility,
    nominal integer NOT NULL CHECK (nominal >= 0),
    occupied integer NOT NULL CHECK (occupied >= 0), reserved integer NOT NULL CHECK (reserved >= 0),
    available integer NOT NULL CHECK (available >= 0), blocked integer NOT NULL CHECK (blocked >= 0),
    PRIMARY KEY (observed_at, facility_id)
);
