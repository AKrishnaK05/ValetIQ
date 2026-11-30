-- ============================================================================
-- ValetIQ Operational OLTP Schema (PostgreSQL 15+)
-- Phase 1 Frozen Baseline Schema
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Enumerations
CREATE TYPE business_type_enum AS ENUM (
    'RESTAURANT', 'HOTEL', 'CAFE', 'HOSPITAL', 'EVENT_VENUE', 'MALL', 'COMMERCIAL'
);

CREATE TYPE facility_status_enum AS ENUM (
    'ACTIVE', 'MAINTENANCE', 'FULL', 'CLOSED'
);

CREATE TYPE vehicle_size_enum AS ENUM (
    'COMPACT', 'STANDARD', 'LARGE'
);

CREATE TYPE space_occupancy_enum AS ENUM (
    'AVAILABLE', 'RESERVED', 'OCCUPIED', 'BLOCKED'
);

CREATE TYPE user_role_enum AS ENUM (
    'SUPER_ADMIN', 'BUSINESS_ADMIN', 'FACILITY_MANAGER', 'VALET'
);

CREATE TYPE valet_availability_enum AS ENUM (
    'OFF_DUTY', 'AVAILABLE', 'BUSY_COLLECTION', 'BUSY_RETRIEVAL', 'ON_BREAK'
);

CREATE TYPE session_status_enum AS ENUM (
    'REQUESTED',
    'COLLECTION_ASSIGNED',
    'RECEIVED',
    'PARKING_ASSIGNED',
    'PARKED',
    'RETRIEVAL_REQUESTED',
    'RETRIEVAL_ASSIGNED',
    'RETRIEVING',
    'READY_FOR_PICKUP',
    'COMPLETED',
    'CANCELLED'
);

CREATE TYPE assignment_status_enum AS ENUM (
    'RESERVED', 'OCCUPIED', 'RELEASED', 'CANCELLED'
);

CREATE TYPE valet_assignment_type_enum AS ENUM (
    'COLLECTION', 'RETRIEVAL'
);

CREATE TYPE valet_assignment_status_enum AS ENUM (
    'ASSIGNED', 'ACCEPTED', 'REJECTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'
);

-- 1. Businesses
CREATE TABLE businesses (
    business_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_code VARCHAR(32) NOT NULL UNIQUE,
    business_name VARCHAR(160) NOT NULL,
    business_type business_type_enum NOT NULL,
    address TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    operating_hours JSONB NOT NULL DEFAULT '{}'::jsonb,
    pricing_config JSONB NOT NULL DEFAULT '{"mode":"WAIVED_BY_BUSINESS","flat_fee":0,"currency":"INR","require_payment_before_handover":false}'::jsonb,
    reminder_config JSONB NOT NULL DEFAULT '{"enabled":true,"default_delay_minutes":90,"use_ml_prediction":false}'::jsonb,
    admin_override_pin_hash VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Parking Facilities (Remote or Adjacent)
CREATE TABLE parking_facilities (
    facility_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    facility_name VARCHAR(160) NOT NULL,
    address TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    total_capacity INTEGER NOT NULL CHECK (total_capacity > 0),
    operating_hours JSONB NOT NULL DEFAULT '{}'::jsonb,
    base_hourly_cost NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    facility_status facility_status_enum NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Business <-> Facility Associations (supports dedicated & shared remote facilities)
CREATE TABLE business_facility_links (
    link_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(business_id) ON DELETE CASCADE,
    facility_id UUID NOT NULL REFERENCES parking_facilities(facility_id) ON DELETE CASCADE,
    distance_meters INTEGER NOT NULL CHECK (distance_meters >= 0),
    walking_time_sec INTEGER NOT NULL CHECK (walking_time_sec >= 0),
    driving_time_sec INTEGER NOT NULL CHECK (driving_time_sec >= 0),
    priority_rank INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (business_id, facility_id)
);

-- 4. Parking Spaces
CREATE TABLE parking_spaces (
    space_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    facility_id UUID NOT NULL REFERENCES parking_facilities(facility_id) ON DELETE CASCADE,
    zone VARCHAR(32) NOT NULL,
    row_label VARCHAR(32) NOT NULL,
    slot_number VARCHAR(32) NOT NULL,
    vehicle_size_compatibility vehicle_size_enum NOT NULL DEFAULT 'STANDARD',
    occupancy_status space_occupancy_enum NOT NULL DEFAULT 'AVAILABLE',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (facility_id, zone, row_label, slot_number)
);
CREATE INDEX idx_spaces_facility_status ON parking_spaces(facility_id, occupancy_status) WHERE is_active = TRUE;

-- 5. Users & Valet Staff
CREATE TABLE users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID REFERENCES businesses(business_id) ON DELETE SET NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(32) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role user_role_enum NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE valet_staff (
    valet_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
    business_id UUID NOT NULL REFERENCES businesses(business_id) ON DELETE CASCADE,
    employee_name VARCHAR(120) NOT NULL,
    joining_date DATE NOT NULL,
    experience_level VARCHAR(16) NOT NULL CHECK (experience_level IN ('JUNIOR', 'MID', 'SENIOR')),
    availability_status valet_availability_enum NOT NULL DEFAULT 'OFF_DUTY',
    current_facility_id UUID REFERENCES parking_facilities(facility_id) ON DELETE SET NULL,
    current_lat DOUBLE PRECISION,
    current_lng DOUBLE PRECISION,
    active_assignment_count INTEGER NOT NULL DEFAULT 0 CHECK (active_assignment_count >= 0),
    avg_retrieval_seconds DOUBLE PRECISION NOT NULL DEFAULT 300.0,
    avg_rating NUMERIC(3, 2) NOT NULL DEFAULT 5.00
);
CREATE INDEX idx_valet_business_avail ON valet_staff(business_id, availability_status);

-- 6. Customers & Vehicles
CREATE TABLE customers (
    customer_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_name VARCHAR(120),
    phone_number VARCHAR(32) NOT NULL UNIQUE,
    registration_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    customer_type VARCHAR(24) NOT NULL DEFAULT 'WALK_IN',
    customer_segment VARCHAR(32) NOT NULL DEFAULT 'STANDARD',
    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE vehicles (
    vehicle_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    registration_number VARCHAR(32) NOT NULL,
    vehicle_model VARCHAR(100) NOT NULL,
    vehicle_type VARCHAR(32) NOT NULL,
    vehicle_size vehicle_size_enum NOT NULL DEFAULT 'STANDARD',
    fuel_type VARCHAR(24) NOT NULL DEFAULT 'PETROL',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (customer_id, registration_number)
);
CREATE INDEX idx_vehicles_reg ON vehicles(registration_number);

-- 7. Valet Sessions (Core Ticket Lifecycle)
CREATE TABLE valet_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_code VARCHAR(24) NOT NULL UNIQUE,
    customer_id UUID NOT NULL REFERENCES customers(customer_id),
    vehicle_id UUID NOT NULL REFERENCES vehicles(vehicle_id),
    business_id UUID NOT NULL REFERENCES businesses(business_id),
    session_status session_status_enum NOT NULL DEFAULT 'REQUESTED',
    request_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    collection_timestamp TIMESTAMPTZ,
    parking_timestamp TIMESTAMPTZ,
    retrieval_request_timestamp TIMESTAMPTZ,
    retrieval_start_timestamp TIMESTAMPTZ,
    vehicle_ready_timestamp TIMESTAMPTZ,
    handover_timestamp TIMESTAMPTZ,
    total_parking_duration_sec INTEGER,
    total_retrieval_time_sec INTEGER,
    estimated_retrieval_eta_sec INTEGER,
    otp_hash VARCHAR(128),
    otp_expires_at TIMESTAMPTZ,
    otp_attempts INTEGER NOT NULL DEFAULT 0,
    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX idx_sessions_business_status ON valet_sessions(business_id, session_status);
CREATE INDEX idx_sessions_customer ON valet_sessions(customer_id, request_timestamp DESC);

-- 8. Vehicle Inspections
CREATE TABLE vehicle_inspections (
    inspection_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    valet_id UUID NOT NULL REFERENCES valet_staff(valet_id),
    fuel_level_pct SMALLINT CHECK (fuel_level_pct BETWEEN 0 AND 100),
    odometer_km INTEGER,
    existing_damage_flag BOOLEAN NOT NULL DEFAULT FALSE,
    damage_notes TEXT,
    photo_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    inspected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Parking Assignments (Strict Mutual Exclusion)
CREATE TABLE parking_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    facility_id UUID NOT NULL REFERENCES parking_facilities(facility_id),
    space_id UUID NOT NULL REFERENCES parking_spaces(space_id),
    allocation_method VARCHAR(32) NOT NULL DEFAULT 'GREEDY',
    allocation_score DOUBLE PRECISION,
    status assignment_status_enum NOT NULL DEFAULT 'RESERVED',
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    parking_confirmed_at TIMESTAMPTZ,
    released_at TIMESTAMPTZ
);

-- CRITICAL INVARIANT: A parking space cannot be concurrently reserved/occupied by two sessions.
CREATE UNIQUE INDEX uq_active_space_assignment
    ON parking_assignments(space_id)
    WHERE status IN ('RESERVED', 'OCCUPIED');

-- CRITICAL INVARIANT: One active session cannot hold multiple active spaces.
CREATE UNIQUE INDEX uq_active_session_assignment
    ON parking_assignments(session_id)
    WHERE status IN ('RESERVED', 'OCCUPIED');

-- 10. Valet Assignments
CREATE TABLE valet_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    valet_id UUID NOT NULL REFERENCES valet_staff(valet_id),
    assignment_type valet_assignment_type_enum NOT NULL,
    assignment_method VARCHAR(32) NOT NULL DEFAULT 'NEAREST',
    status valet_assignment_status_enum NOT NULL DEFAULT 'ASSIGNED',
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    estimated_duration_sec INTEGER,
    rejection_reason TEXT
);
CREATE INDEX idx_valet_assignments_active ON valet_assignments(valet_id, status);

-- 11. Retrieval Reminders
CREATE TABLE retrieval_reminders (
    reminder_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    scheduled_for TIMESTAMPTZ NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED', 'SENT', 'CANCELLED')),
    trigger_source VARCHAR(24) NOT NULL DEFAULT 'FIXED_TIMER',
    sent_at TIMESTAMPTZ,
    cancelled_at TIMESTAMPTZ,
    cancelled_reason VARCHAR(64)
);
CREATE INDEX idx_reminders_due ON retrieval_reminders(scheduled_for) WHERE status = 'SCHEDULED';

-- 12. Payments
CREATE TABLE payments (
    payment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    amount NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(8) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(24) NOT NULL DEFAULT 'WAIVED_BY_BUSINESS',
    payment_status VARCHAR(24) NOT NULL DEFAULT 'WAIVED',
    paid_at TIMESTAMPTZ
);

-- 13. Customer Reviews (1 review per session enforced)
CREATE TABLE reviews (
    review_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    customer_id UUID NOT NULL REFERENCES customers(customer_id),
    business_id UUID NOT NULL REFERENCES businesses(business_id),
    overall_rating SMALLINT NOT NULL CHECK (overall_rating BETWEEN 1 AND 5),
    waiting_time_rating SMALLINT NOT NULL CHECK (waiting_time_rating BETWEEN 1 AND 5),
    staff_behavior_rating SMALLINT NOT NULL CHECK (staff_behavior_rating BETWEEN 1 AND 5),
    vehicle_handling_rating SMALLINT NOT NULL CHECK (vehicle_handling_rating BETWEEN 1 AND 5),
    communication_rating SMALLINT NOT NULL CHECK (communication_rating BETWEEN 1 AND 5),
    written_feedback TEXT,
    sentiment_label VARCHAR(16) CHECK (sentiment_label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE')),
    review_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13b. Optional Customer Valet Tips (submitted online post-handover / with review)
CREATE TABLE valet_tips (
    tip_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE,
    valet_id UUID NOT NULL REFERENCES valet_staff(valet_id),
    customer_id UUID NOT NULL REFERENCES customers(customer_id),
    amount NUMERIC(10, 2) NOT NULL CHECK (amount > 0),
    currency VARCHAR(8) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(24) NOT NULL DEFAULT 'UPI',
    payment_status VARCHAR(24) NOT NULL DEFAULT 'PAID',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. Notification & Audit Logs + Transactional Outbox
CREATE TABLE notification_logs (
    notification_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES valet_sessions(session_id) ON DELETE SET NULL,
    channel VARCHAR(24) NOT NULL,
    template_name VARCHAR(64) NOT NULL,
    external_message_id VARCHAR(128),
    delivery_status VARCHAR(24) NOT NULL DEFAULT 'SENT',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    audit_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_type VARCHAR(24) NOT NULL,
    actor_id VARCHAR(64) NOT NULL,
    business_id UUID,
    session_id UUID,
    action VARCHAR(64) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE outbox_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type VARCHAR(48) NOT NULL,
    aggregate_id UUID NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ,
    retry_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_outbox_unpublished ON outbox_events(created_at) WHERE published_at IS NULL;
