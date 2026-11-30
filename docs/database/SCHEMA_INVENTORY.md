# Operational OLTP schema inventory

The inventory below describes the frozen Phase 2 baseline. Phase 3 adds `parking_facilities.owner_business_id` and `customers.business_id` as nullable business foreign keys, indexes owners and tenants, and replaces global phone uniqueness with `uq_customer_business_phone`. It adds nullable `valet_sessions.request_key` and `request_fingerprint` with a venue-scoped unique request-key index, nullable `users.auth_revoked_at`, and non-null `retrieval_reminders.retry_count` defaulting to zero. The partial `uq_active_valet_assignment` index protects one active assignment per session and assignment type. Existing ticket storage holds a digest and pickup-code storage holds a nonce and HMAC. The frozen head extensions are in `backend/app/database/schema_0004.py`.

This inventory compares the frozen operational revision `0003_operational_baseline` with the original PostgreSQL SQL bootstrap. The new PostgreSQL migration uses an ORM-compatible representation. The installed schema is checked by the migration verifier and the ORM drift command.

- **Required** means SQL `NOT NULL`. `?` in a default column means no default at that layer. ORM defaults are supplied before an application insert. SQL clients supply those values themselves.
- **PostgreSQL types** use `DOUBLE PRECISION` for SQLAlchemy's unqualified `Float`, and native enum names are listed below. `TIMESTAMPTZ` is PostgreSQL `TIMESTAMP WITH TIME ZONE`.
- **Legacy SQL** preserves the original per-column declaration for comparison. `Absent` identifies the additive QR and GPS fields. The file is historical evidence and is never mounted as a PostgreSQL initializer.
- **SQLite development** uses text enum values with the character lengths shown in the enum table and `DATETIME` for timestamps. SQLite has no native timestamptz or PostgreSQL row-level lock semantics. PostgreSQL-only domain checks listed below are absent in SQLite. SQLite schema compatibility permits the two QR defaults to be absent in an already compatible dev file.
- **Storage differences** include UUID to VARCHAR(36), legacy fixture server-generated UUIDs/timestamps to ORM-generated values, JSONB to JSON, and `businesses.pricing_config` to `pricing_configuration`. The canonical `users.password_hash` is VARCHAR(255) instead of legacy TEXT. Migration verifies and adopts the ORM-era shape. The UUID/bootstrap shape requires a separate logical copy.
- **Version metadata** uses `valetiq_schema_version(version_num VARCHAR(32) PRIMARY KEY)`. Adoption preserves an existing historical `alembic_version` table and does not use it as authority.
- **Entity mapping** covers 19 OLTP tables and 194 columns. Retrieval requests are represented by session state and timestamps and by valet retrieval assignments. `outbox_events` stores transactional operational events. There is no separate `retrieval_requests` or `operational_events` OLTP table.

## Enum storage

| PostgreSQL enum | SQLite type | Labels |
| --- | --- | --- |
| `businesstype` | `VARCHAR(11)` | `RESTAURANT`, `HOTEL`, `CAFE`, `HOSPITAL`, `EVENT_VENUE`, `MALL`, `COMMERCIAL` |
| `facilitystatus` | `VARCHAR(11)` | `ACTIVE`, `MAINTENANCE`, `FULL`, `CLOSED` |
| `parkingassignmentstatus` | `VARCHAR(9)` | `RESERVED`, `OCCUPIED`, `RELEASED`, `CANCELLED` |
| `sentimentlabel` | `VARCHAR(8)` | `POSITIVE`, `NEUTRAL`, `NEGATIVE` |
| `sessionstatus` | `VARCHAR(19)` | `REQUESTED`, `COLLECTION_ASSIGNED`, `RECEIVED`, `PARKING_ASSIGNED`, `PARKED`, `RETRIEVAL_REQUESTED`, `RETRIEVAL_ASSIGNED`, `RETRIEVING`, `READY_FOR_PICKUP`, `COMPLETED`, `CANCELLED` |
| `spaceoccupancy` | `VARCHAR(9)` | `AVAILABLE`, `RESERVED`, `OCCUPIED`, `BLOCKED` |
| `userrole` | `VARCHAR(16)` | `SUPER_ADMIN`, `BUSINESS_ADMIN`, `FACILITY_MANAGER`, `VALET` |
| `valetassignmentstatus` | `VARCHAR(11)` | `ASSIGNED`, `ACCEPTED`, `REJECTED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED` |
| `valetassignmenttype` | `VARCHAR(10)` | `COLLECTION`, `RETRIEVAL` |
| `valetavailability` | `VARCHAR(15)` | `OFF_DUTY`, `AVAILABLE`, `BUSY_COLLECTION`, `BUSY_RETRIEVAL`, `ON_BREAK` |
| `vehiclesize` | `VARCHAR(8)` | `COMPACT`, `STANDARD`, `LARGE` |

The default pricing policy is waived by the business, with fee 0 in INR and no pre-handover payment requirement. The reminder policy is enabled, uses 90 minutes, and disables ML scheduling by default. `businesses.updated_at` and `parking_facilities.updated_at` also update through the ORM.

## Tables and constraints

### audit_logs

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `audit_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `actor_type` | `VARCHAR(24)` | Yes | ? | ? | `VARCHAR(24) NOT NULL` |
| `actor_id` | `VARCHAR(64)` | Yes | ? | ? | `VARCHAR(64) NOT NULL` |
| `business_id` | `VARCHAR(36)` | No | ? | ? | `UUID` |
| `session_id` | `VARCHAR(36)` | No | ? | ? | `UUID` |
| `action` | `VARCHAR(64)` | Yes | ? | ? | `VARCHAR(64) NOT NULL` |
| `details` | `JSON` | Yes | ? | {} | `JSONB NOT NULL DEFAULT '{}'::jsonb` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `audit_id`.
- Index `ix_audit_logs_business_id` on `business_id`.
- Index `ix_audit_logs_session_id` on `session_id`.

### businesses

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `business_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `business_code` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL UNIQUE` |
| `business_name` | `VARCHAR(160)` | Yes | ? | ? | `VARCHAR(160) NOT NULL` |
| `business_type` | `businesstype` | Yes | ? | ? | `business_type_enum NOT NULL` |
| `address` | `TEXT` | Yes | ? | ? | `TEXT NOT NULL` |
| `latitude` | `DOUBLE PRECISION` | Yes | ? | `28.5355` | `DOUBLE PRECISION NOT NULL` |
| `longitude` | `DOUBLE PRECISION` | Yes | ? | `77.21` | `DOUBLE PRECISION NOT NULL` |
| `operating_hours` | `JSON` | Yes | ? | {} | `JSONB NOT NULL DEFAULT '{}'::jsonb` |
| `pricing_configuration` | `JSON` | Yes | ? | default pricing policy | `JSONB NOT NULL DEFAULT '{"mode":"WAIVED_BY_BUSINESS","flat_fee":0,"currency":"INR","require_payment_before_handover":false}'::jsonb` |
| `reminder_config` | `JSON` | Yes | ? | default reminder policy | `JSONB NOT NULL DEFAULT '{"enabled":true,"default_delay_minutes":90,"use_ml_prediction":false}'::jsonb` |
| `admin_override_pin_hash` | `VARCHAR(255)` | No | ? | ? | `VARCHAR(255)` |
| `qr_token` | `VARCHAR(64)` | No | ? | random QR token | Absent |
| `qr_active` | `BOOLEAN` | Yes | `true` | `True` | Absent |
| `is_active` | `BOOLEAN` | Yes | ? | `True` | `BOOLEAN NOT NULL DEFAULT TRUE` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `updated_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `business_id`.
- Unique index `ix_businesses_business_code` on `business_code`.
- Unique index `ix_businesses_qr_token` on `qr_token`.

### customers

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `customer_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `customer_name` | `VARCHAR(120)` | No | ? | ? | `VARCHAR(120)` |
| `phone_number` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL UNIQUE` |
| `registration_date` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `customer_type` | `VARCHAR(24)` | Yes | ? | `'WALK_IN'` | `VARCHAR(24) NOT NULL DEFAULT 'WALK_IN'` |
| `customer_segment` | `VARCHAR(32)` | Yes | ? | `'STANDARD'` | `VARCHAR(32) NOT NULL DEFAULT 'STANDARD'` |
| `is_synthetic` | `BOOLEAN` | Yes | ? | `False` | `BOOLEAN NOT NULL DEFAULT FALSE` |

- Primary key `customer_id`.
- Unique index `ix_customers_phone_number` on `phone_number`.

### outbox_events

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `event_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `aggregate_type` | `VARCHAR(48)` | Yes | ? | ? | `VARCHAR(48) NOT NULL` |
| `aggregate_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL` |
| `event_type` | `VARCHAR(64)` | Yes | ? | ? | `VARCHAR(64) NOT NULL` |
| `payload` | `JSON` | Yes | ? | ? | `JSONB NOT NULL` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `published_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `retry_count` | `INTEGER` | Yes | ? | `0` | `INTEGER NOT NULL DEFAULT 0` |

- Primary key `event_id`.
- Index `idx_outbox_unpub` on `created_at` where `published_at IS NULL`.

### parking_facilities

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `facility_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `facility_name` | `VARCHAR(160)` | Yes | ? | ? | `VARCHAR(160) NOT NULL` |
| `address` | `TEXT` | Yes | ? | ? | `TEXT NOT NULL` |
| `latitude` | `DOUBLE PRECISION` | Yes | ? | `28.5355` | `DOUBLE PRECISION NOT NULL` |
| `longitude` | `DOUBLE PRECISION` | Yes | ? | `77.21` | `DOUBLE PRECISION NOT NULL` |
| `total_capacity` | `INTEGER` | Yes | ? | ? | `INTEGER NOT NULL CHECK (total_capacity > 0)` |
| `operating_hours` | `JSON` | Yes | ? | {} | `JSONB NOT NULL DEFAULT '{}'::jsonb` |
| `base_hourly_cost` | `NUMERIC(10, 2)` | Yes | ? | `0.0` | `NUMERIC(10, 2) NOT NULL DEFAULT 0.00` |
| `facility_status` | `facilitystatus` | Yes | ? | `ACTIVE` | `facility_status_enum NOT NULL DEFAULT 'ACTIVE'` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `updated_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `facility_id`.
- PostgreSQL check `ck_facilities_capacity` enforces `total_capacity > 0`.

### business_facility_links

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `link_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `business_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES businesses(business_id) ON DELETE CASCADE` |
| `facility_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES parking_facilities(facility_id) ON DELETE CASCADE` |
| `distance_meters` | `INTEGER` | Yes | ? | ? | `INTEGER NOT NULL CHECK (distance_meters >= 0)` |
| `walking_time_sec` | `INTEGER` | Yes | ? | ? | `INTEGER NOT NULL CHECK (walking_time_sec >= 0)` |
| `driving_time_sec` | `INTEGER` | Yes | ? | ? | `INTEGER NOT NULL CHECK (driving_time_sec >= 0)` |
| `priority_rank` | `INTEGER` | Yes | ? | `1` | `INTEGER NOT NULL DEFAULT 1` |
| `is_active` | `BOOLEAN` | Yes | ? | `True` | `BOOLEAN NOT NULL DEFAULT TRUE` |

- Primary key `link_id`.
- Foreign key `business_id` references `businesses.business_id` with `ON DELETE CASCADE`.
- Foreign key `facility_id` references `parking_facilities.facility_id` with `ON DELETE CASCADE`.
- Unique constraint `uq_business_facility` on `business_id, facility_id`.
- Index `ix_business_facility_links_business_id` on `business_id`.
- Index `ix_business_facility_links_facility_id` on `facility_id`.
- PostgreSQL check `ck_links_distance` enforces `distance_meters >= 0`.
- PostgreSQL check `ck_links_walk` enforces `walking_time_sec >= 0`.
- PostgreSQL check `ck_links_drive` enforces `driving_time_sec >= 0`.

### parking_spaces

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `space_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `facility_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES parking_facilities(facility_id) ON DELETE CASCADE` |
| `zone` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL` |
| `row_label` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL` |
| `slot_number` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL` |
| `vehicle_size_compatibility` | `vehiclesize` | Yes | ? | `STANDARD` | `vehicle_size_enum NOT NULL DEFAULT 'STANDARD'` |
| `occupancy_status` | `spaceoccupancy` | Yes | ? | `AVAILABLE` | `space_occupancy_enum NOT NULL DEFAULT 'AVAILABLE'` |
| `is_active` | `BOOLEAN` | Yes | ? | `True` | `BOOLEAN NOT NULL DEFAULT TRUE` |

- Primary key `space_id`.
- Foreign key `facility_id` references `parking_facilities.facility_id` with `ON DELETE CASCADE`.
- Unique constraint `uq_facility_zone_row_slot` on `facility_id, zone, row_label, slot_number`.
- Index `idx_spaces_fac_status` on `facility_id, occupancy_status`.

### users

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `user_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `business_id` | `VARCHAR(36)` | No | ? | ? | `UUID REFERENCES businesses(business_id) ON DELETE SET NULL` |
| `email` | `VARCHAR(255)` | Yes | ? | ? | `VARCHAR(255) NOT NULL UNIQUE` |
| `phone` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL UNIQUE` |
| `password_hash` | `VARCHAR(255)` | Yes | ? | ? | `TEXT NOT NULL` |
| `role` | `userrole` | Yes | ? | ? | `user_role_enum NOT NULL` |
| `is_active` | `BOOLEAN` | Yes | ? | `True` | `BOOLEAN NOT NULL DEFAULT TRUE` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `user_id`.
- Foreign key `business_id` references `businesses.business_id` with `ON DELETE SET NULL`.
- Unique constraint on `phone`.
- Index `ix_users_business_id` on `business_id`.
- Unique index `ix_users_email` on `email`.

### vehicles

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `vehicle_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `customer_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE` |
| `registration_number` | `VARCHAR(32)` | Yes | ? | ? | `VARCHAR(32) NOT NULL` |
| `vehicle_model` | `VARCHAR(100)` | Yes | ? | ? | `VARCHAR(100) NOT NULL` |
| `vehicle_type` | `VARCHAR(32)` | Yes | ? | `'SEDAN'` | `VARCHAR(32) NOT NULL` |
| `vehicle_size` | `vehiclesize` | Yes | ? | `STANDARD` | `vehicle_size_enum NOT NULL DEFAULT 'STANDARD'` |
| `vehicle_color` | `VARCHAR(32)` | No | ? | ? | Absent |
| `fuel_type` | `VARCHAR(24)` | Yes | ? | `'PETROL'` | `VARCHAR(24) NOT NULL DEFAULT 'PETROL'` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `vehicle_id`.
- Foreign key `customer_id` references `customers.customer_id` with `ON DELETE CASCADE`.
- Unique constraint `uq_customer_vehicle_reg` on `customer_id, registration_number`.
- Index `ix_vehicles_customer_id` on `customer_id`.
- Index `ix_vehicles_registration_number` on `registration_number`.

### valet_sessions

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `session_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `ticket_code` | `VARCHAR(24)` | Yes | ? | ? | `VARCHAR(24) NOT NULL UNIQUE` |
| `customer_token` | `VARCHAR(64)` | No | ? | random ticket token | Absent |
| `request_channel` | `VARCHAR(24)` | Yes | `QR_WEB` | `'QR_WEB'` | Absent |
| `customer_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES customers(customer_id)` |
| `vehicle_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES vehicles(vehicle_id)` |
| `business_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES businesses(business_id)` |
| `session_status` | `sessionstatus` | Yes | ? | `REQUESTED` | `session_status_enum NOT NULL DEFAULT 'REQUESTED'` |
| `request_timestamp` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `collection_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `parking_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `retrieval_request_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `retrieval_start_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `vehicle_ready_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `handover_timestamp` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `total_parking_duration_sec` | `INTEGER` | No | ? | ? | `INTEGER` |
| `total_retrieval_time_sec` | `INTEGER` | No | ? | ? | `INTEGER` |
| `estimated_retrieval_eta_sec` | `INTEGER` | No | ? | ? | `INTEGER` |
| `otp_hash` | `VARCHAR(128)` | No | ? | ? | `VARCHAR(128)` |
| `otp_expires_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `otp_attempts` | `INTEGER` | Yes | ? | `0` | `INTEGER NOT NULL DEFAULT 0` |
| `is_synthetic` | `BOOLEAN` | Yes | ? | `False` | `BOOLEAN NOT NULL DEFAULT FALSE` |

- Primary key `session_id`.
- Foreign key `business_id` references `businesses.business_id` with `ON DELETE NO ACTION`.
- Foreign key `customer_id` references `customers.customer_id` with `ON DELETE NO ACTION`.
- Foreign key `vehicle_id` references `vehicles.vehicle_id` with `ON DELETE NO ACTION`.
- Index `idx_sessions_biz_status` on `business_id, session_status`.
- Index `idx_sessions_cust_req` on `customer_id, request_timestamp`.
- Unique index `ix_valet_sessions_customer_token` on `customer_token`.
- Unique index `ix_valet_sessions_ticket_code` on `ticket_code`.

### valet_staff

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `valet_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE` |
| `business_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES businesses(business_id) ON DELETE CASCADE` |
| `employee_name` | `VARCHAR(120)` | Yes | ? | ? | `VARCHAR(120) NOT NULL` |
| `joining_date` | `DATE` | Yes | ? | today | `DATE NOT NULL` |
| `experience_level` | `VARCHAR(16)` | Yes | ? | `'MID'` | `VARCHAR(16) NOT NULL CHECK (experience_level IN ('JUNIOR', 'MID', 'SENIOR'))` |
| `availability_status` | `valetavailability` | Yes | ? | `OFF_DUTY` | `valet_availability_enum NOT NULL DEFAULT 'OFF_DUTY'` |
| `current_facility_id` | `VARCHAR(36)` | No | ? | ? | `UUID REFERENCES parking_facilities(facility_id) ON DELETE SET NULL` |
| `current_lat` | `DOUBLE PRECISION` | No | ? | ? | `DOUBLE PRECISION` |
| `current_lng` | `DOUBLE PRECISION` | No | ? | ? | `DOUBLE PRECISION` |
| `gps_tracking_active` | `BOOLEAN` | Yes | ? | `False` | Absent |
| `active_assignment_count` | `INTEGER` | Yes | ? | `0` | `INTEGER NOT NULL DEFAULT 0 CHECK (active_assignment_count >= 0)` |
| `avg_retrieval_seconds` | `DOUBLE PRECISION` | Yes | ? | `300.0` | `DOUBLE PRECISION NOT NULL DEFAULT 300.0` |
| `avg_rating` | `NUMERIC(3, 2)` | Yes | ? | `5.0` | `NUMERIC(3, 2) NOT NULL DEFAULT 5.00` |

- Primary key `valet_id`.
- Foreign key `business_id` references `businesses.business_id` with `ON DELETE CASCADE`.
- Foreign key `current_facility_id` references `parking_facilities.facility_id` with `ON DELETE SET NULL`.
- Foreign key `user_id` references `users.user_id` with `ON DELETE CASCADE`.
- Unique constraint on `user_id`.
- Index `ix_valet_staff_availability_status` on `availability_status`.
- Index `ix_valet_staff_business_id` on `business_id`.
- PostgreSQL check `ck_valets_experience` enforces `experience_level IN ('JUNIOR', 'MID', 'SENIOR')`.
- PostgreSQL check `ck_valets_assignment_count` enforces `active_assignment_count >= 0`.

### notification_logs

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `notification_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | No | ? | ? | `UUID REFERENCES valet_sessions(session_id) ON DELETE SET NULL` |
| `channel` | `VARCHAR(24)` | Yes | ? | ? | `VARCHAR(24) NOT NULL` |
| `template_name` | `VARCHAR(64)` | Yes | ? | ? | `VARCHAR(64) NOT NULL` |
| `external_message_id` | `VARCHAR(128)` | No | ? | ? | `VARCHAR(128)` |
| `delivery_status` | `VARCHAR(24)` | Yes | ? | `'SENT'` | `VARCHAR(24) NOT NULL DEFAULT 'SENT'` |
| `payload` | `JSON` | Yes | ? | {} | `JSONB NOT NULL DEFAULT '{}'::jsonb` |
| `sent_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `notification_id`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE SET NULL`.
- Index `ix_notification_logs_session_id` on `session_id`.

### parking_assignments

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `assignment_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `facility_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES parking_facilities(facility_id)` |
| `space_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES parking_spaces(space_id)` |
| `allocation_method` | `VARCHAR(32)` | Yes | ? | `'GREEDY'` | `VARCHAR(32) NOT NULL DEFAULT 'GREEDY'` |
| `allocation_score` | `DOUBLE PRECISION` | No | ? | ? | `DOUBLE PRECISION` |
| `status` | `parkingassignmentstatus` | Yes | ? | `RESERVED` | `assignment_status_enum NOT NULL DEFAULT 'RESERVED'` |
| `assigned_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `parking_confirmed_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `released_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |

- Primary key `assignment_id`.
- Foreign key `facility_id` references `parking_facilities.facility_id` with `ON DELETE NO ACTION`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Foreign key `space_id` references `parking_spaces.space_id` with `ON DELETE NO ACTION`.
- Unique index `uq_active_session_assignment` on `session_id` where `status IN ('RESERVED', 'OCCUPIED')`.
- Unique index `uq_active_space_assignment` on `space_id` where `status IN ('RESERVED', 'OCCUPIED')`.

### payments

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `payment_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `amount` | `NUMERIC(10, 2)` | Yes | ? | `0.0` | `NUMERIC(10, 2) NOT NULL DEFAULT 0.00` |
| `currency` | `VARCHAR(8)` | Yes | ? | `'INR'` | `VARCHAR(8) NOT NULL DEFAULT 'INR'` |
| `payment_method` | `VARCHAR(24)` | Yes | ? | `'WAIVED_BY_BUSINESS'` | `VARCHAR(24) NOT NULL DEFAULT 'WAIVED_BY_BUSINESS'` |
| `payment_status` | `VARCHAR(24)` | Yes | ? | `'WAIVED'` | `VARCHAR(24) NOT NULL DEFAULT 'WAIVED'` |
| `paid_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |

- Primary key `payment_id`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Unique constraint on `session_id`.

### retrieval_reminders

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `reminder_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `scheduled_for` | `TIMESTAMPTZ` | Yes | ? | ? | `TIMESTAMPTZ NOT NULL` |
| `status` | `VARCHAR(24)` | Yes | ? | `'SCHEDULED'` | `VARCHAR(24) NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED', 'SENT', 'CANCELLED'))` |
| `trigger_source` | `VARCHAR(24)` | Yes | ? | `'FIXED_TIMER'` | `VARCHAR(24) NOT NULL DEFAULT 'FIXED_TIMER'` |
| `sent_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `cancelled_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `cancelled_reason` | `VARCHAR(64)` | No | ? | ? | `VARCHAR(64)` |

- Primary key `reminder_id`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Index `ix_retrieval_reminders_scheduled_for` on `scheduled_for`.
- Index `ix_retrieval_reminders_session_id` on `session_id`.
- PostgreSQL check `ck_reminders_status` enforces `status IN ('SCHEDULED', 'SENT', 'CANCELLED')`.

### reviews

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `review_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `customer_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES customers(customer_id)` |
| `business_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES businesses(business_id)` |
| `overall_rating` | `SMALLINT` | Yes | ? | ? | `SMALLINT NOT NULL CHECK (overall_rating BETWEEN 1 AND 5)` |
| `waiting_time_rating` | `SMALLINT` | Yes | ? | ? | `SMALLINT NOT NULL CHECK (waiting_time_rating BETWEEN 1 AND 5)` |
| `staff_behavior_rating` | `SMALLINT` | Yes | ? | ? | `SMALLINT NOT NULL CHECK (staff_behavior_rating BETWEEN 1 AND 5)` |
| `vehicle_handling_rating` | `SMALLINT` | Yes | ? | ? | `SMALLINT NOT NULL CHECK (vehicle_handling_rating BETWEEN 1 AND 5)` |
| `communication_rating` | `SMALLINT` | Yes | ? | ? | `SMALLINT NOT NULL CHECK (communication_rating BETWEEN 1 AND 5)` |
| `written_feedback` | `TEXT` | No | ? | ? | `TEXT` |
| `sentiment_label` | `sentimentlabel` | No | ? | ? | `VARCHAR(16) CHECK (sentiment_label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE'))` |
| `review_timestamp` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `review_id`.
- Foreign key `business_id` references `businesses.business_id` with `ON DELETE NO ACTION`.
- Foreign key `customer_id` references `customers.customer_id` with `ON DELETE NO ACTION`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Unique constraint on `session_id`.
- Index `ix_reviews_business_id` on `business_id`.
- PostgreSQL check `ck_reviews_overall_rating` enforces `overall_rating >= 1 AND overall_rating <= 5`.
- PostgreSQL check `ck_reviews_waiting_time_rating` enforces `waiting_time_rating >= 1 AND waiting_time_rating <= 5`.
- PostgreSQL check `ck_reviews_staff_behavior_rating` enforces `staff_behavior_rating >= 1 AND staff_behavior_rating <= 5`.
- PostgreSQL check `ck_reviews_vehicle_handling_rating` enforces `vehicle_handling_rating >= 1 AND vehicle_handling_rating <= 5`.
- PostgreSQL check `ck_reviews_communication_rating` enforces `communication_rating >= 1 AND communication_rating <= 5`.

### valet_assignments

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `assignment_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `valet_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_staff(valet_id)` |
| `assignment_type` | `valetassignmenttype` | Yes | ? | ? | `valet_assignment_type_enum NOT NULL` |
| `assignment_method` | `VARCHAR(32)` | Yes | ? | `'NEAREST'` | `VARCHAR(32) NOT NULL DEFAULT 'NEAREST'` |
| `status` | `valetassignmentstatus` | Yes | ? | `ASSIGNED` | `valet_assignment_status_enum NOT NULL DEFAULT 'ASSIGNED'` |
| `assigned_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `accepted_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `started_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `completed_at` | `TIMESTAMPTZ` | No | ? | ? | `TIMESTAMPTZ` |
| `estimated_duration_sec` | `INTEGER` | No | ? | ? | `INTEGER` |
| `rejection_reason` | `TEXT` | No | ? | ? | `TEXT` |

- Primary key `assignment_id`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Foreign key `valet_id` references `valet_staff.valet_id` with `ON DELETE NO ACTION`.
- Index `idx_va_valet_status` on `valet_id, status`.
- Index `ix_valet_assignments_session_id` on `session_id`.

### valet_tips

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `tip_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `valet_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_staff(valet_id)` |
| `customer_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES customers(customer_id)` |
| `amount` | `NUMERIC(10, 2)` | Yes | ? | ? | `NUMERIC(10, 2) NOT NULL CHECK (amount > 0)` |
| `currency` | `VARCHAR(8)` | Yes | ? | `'INR'` | `VARCHAR(8) NOT NULL DEFAULT 'INR'` |
| `payment_method` | `VARCHAR(24)` | Yes | ? | `'UPI'` | `VARCHAR(24) NOT NULL DEFAULT 'UPI'` |
| `payment_status` | `VARCHAR(24)` | Yes | ? | `'PAID'` | `VARCHAR(24) NOT NULL DEFAULT 'PAID'` |
| `created_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `tip_id`.
- Foreign key `customer_id` references `customers.customer_id` with `ON DELETE NO ACTION`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Foreign key `valet_id` references `valet_staff.valet_id` with `ON DELETE NO ACTION`.
- Unique constraint on `session_id`.
- Index `ix_valet_tips_valet_id` on `valet_id`.
- PostgreSQL check `ck_tips_positive_amount` enforces `amount > 0`.

### vehicle_inspections

| Column | PostgreSQL type | Required | SQL default | ORM default | Original SQL declaration |
| --- | --- | --- | --- | --- | --- |
| `inspection_id` | `VARCHAR(36)` | Yes | ? | UUID4 string | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `session_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL UNIQUE REFERENCES valet_sessions(session_id) ON DELETE CASCADE` |
| `valet_id` | `VARCHAR(36)` | Yes | ? | ? | `UUID NOT NULL REFERENCES valet_staff(valet_id)` |
| `fuel_level_pct` | `SMALLINT` | No | ? | ? | `SMALLINT CHECK (fuel_level_pct BETWEEN 0 AND 100)` |
| `odometer_km` | `INTEGER` | No | ? | ? | `INTEGER` |
| `existing_damage_flag` | `BOOLEAN` | Yes | ? | `False` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `damage_notes` | `TEXT` | No | ? | ? | `TEXT` |
| `photo_urls` | `JSON` | Yes | ? | [] | `JSONB NOT NULL DEFAULT '[]'::jsonb` |
| `inspected_at` | `TIMESTAMPTZ` | Yes | ? | UTC now | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

- Primary key `inspection_id`.
- Foreign key `session_id` references `valet_sessions.session_id` with `ON DELETE CASCADE`.
- Foreign key `valet_id` references `valet_staff.valet_id` with `ON DELETE NO ACTION`.
- Unique constraint on `session_id`.
- PostgreSQL check `ck_inspections_fuel` enforces `fuel_level_pct >= 0 AND fuel_level_pct <= 100`.

## Original SQL index comparison

The SQL bootstrap embedded unique constraints, UUID PK defaults and FK declarations as shown above. Its explicitly named indexes are listed here. The two active-assignment partial predicates and unique semantics are preserved unchanged.

| Original index | Operational equivalent |
| --- | --- |
| `idx_spaces_facility_status` | `idx_spaces_fac_status` covers facility and occupancy across all rows. |
| `idx_valet_business_avail` | Separate business and availability indexes on valet staff. |
| `idx_vehicles_reg` | `ix_vehicles_registration_number`. |
| `idx_sessions_business_status` | `idx_sessions_biz_status`. |
| `idx_sessions_customer` | `idx_sessions_cust_req` with default timestamp ordering. |
| `uq_active_space_assignment` | Same name and active predicate over space ID. |
| `uq_active_session_assignment` | Same name and active predicate over session ID. |
| `idx_valet_assignments_active` | `idx_va_valet_status` plus session lookup index. |
| `idx_reminders_due` | Scheduled-time and session indexes. Scheduled time covers all statuses. |
| `idx_outbox_unpublished` | `idx_outbox_unpub` with the same unpublished predicate. |

The bootstrap also installed `pgcrypto` for server-side UUID defaults. The operational schema does not require that extension. The preserved original SQL file lists its exact legacy constraint and index expressions.
