"""Frozen OLTP table definitions for revision 0003_operational_baseline.

Application defaults live in the ORM. Only the two QR compatibility defaults
are defined at the database level.
"""

import sqlalchemy as sa


schema = sa.MetaData()

sa.Table(
    'audit_logs', schema,
    sa.Column('audit_id', sa.String(length=36), primary_key=True),
    sa.Column('actor_type', sa.String(length=24), nullable=False),
    sa.Column('actor_id', sa.String(length=64), nullable=False),
    sa.Column('business_id', sa.String(length=36)),
    sa.Column('session_id', sa.String(length=36)),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('details', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
)
sa.Index('ix_audit_logs_business_id', schema.tables['audit_logs'].c.business_id)
sa.Index('ix_audit_logs_session_id', schema.tables['audit_logs'].c.session_id)

sa.Table(
    'businesses', schema,
    sa.Column('business_id', sa.String(length=36), primary_key=True),
    sa.Column('business_code', sa.String(length=32), nullable=False),
    sa.Column('business_name', sa.String(length=160), nullable=False),
    sa.Column('business_type', sa.Enum('RESTAURANT', 'HOTEL', 'CAFE', 'HOSPITAL', 'EVENT_VENUE', 'MALL', 'COMMERCIAL', name='businesstype'), nullable=False),
    sa.Column('address', sa.Text(), nullable=False),
    sa.Column('latitude', sa.Float(), nullable=False),
    sa.Column('longitude', sa.Float(), nullable=False),
    sa.Column('operating_hours', sa.JSON(), nullable=False),
    sa.Column('pricing_configuration', sa.JSON(), nullable=False),
    sa.Column('reminder_config', sa.JSON(), nullable=False),
    sa.Column('admin_override_pin_hash', sa.String(length=255)),
    sa.Column('qr_token', sa.String(length=64)),
    sa.Column('qr_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
)
sa.Index('ix_businesses_business_code', schema.tables['businesses'].c.business_code, unique=True)
sa.Index('ix_businesses_qr_token', schema.tables['businesses'].c.qr_token, unique=True)

sa.Table(
    'customers', schema,
    sa.Column('customer_id', sa.String(length=36), primary_key=True),
    sa.Column('customer_name', sa.String(length=120)),
    sa.Column('phone_number', sa.String(length=32), nullable=False),
    sa.Column('registration_date', sa.DateTime(timezone=True), nullable=False),
    sa.Column('customer_type', sa.String(length=24), nullable=False),
    sa.Column('customer_segment', sa.String(length=32), nullable=False),
    sa.Column('is_synthetic', sa.Boolean(), nullable=False),
)
sa.Index('ix_customers_phone_number', schema.tables['customers'].c.phone_number, unique=True)

sa.Table(
    'outbox_events', schema,
    sa.Column('event_id', sa.String(length=36), primary_key=True),
    sa.Column('aggregate_type', sa.String(length=48), nullable=False),
    sa.Column('aggregate_id', sa.String(length=36), nullable=False),
    sa.Column('event_type', sa.String(length=64), nullable=False),
    sa.Column('payload', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True)),
    sa.Column('retry_count', sa.Integer(), nullable=False),
)
sa.Index(
    'idx_outbox_unpub', schema.tables['outbox_events'].c.created_at,
    postgresql_where=sa.text('published_at IS NULL'),
    sqlite_where=sa.text('published_at IS NULL'),
)

sa.Table(
    'parking_facilities', schema,
    sa.Column('facility_id', sa.String(length=36), primary_key=True),
    sa.Column('facility_name', sa.String(length=160), nullable=False),
    sa.Column('address', sa.Text(), nullable=False),
    sa.Column('latitude', sa.Float(), nullable=False),
    sa.Column('longitude', sa.Float(), nullable=False),
    sa.Column('total_capacity', sa.Integer(), nullable=False),
    sa.Column('operating_hours', sa.JSON(), nullable=False),
    sa.Column('base_hourly_cost', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('facility_status', sa.Enum('ACTIVE', 'MAINTENANCE', 'FULL', 'CLOSED', name='facilitystatus'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
)

sa.Table(
    'business_facility_links', schema,
    sa.Column('link_id', sa.String(length=36), primary_key=True),
    sa.Column('business_id', sa.String(length=36), sa.ForeignKey('businesses.business_id', ondelete='CASCADE'), nullable=False),
    sa.Column('facility_id', sa.String(length=36), sa.ForeignKey('parking_facilities.facility_id', ondelete='CASCADE'), nullable=False),
    sa.Column('distance_meters', sa.Integer(), nullable=False),
    sa.Column('walking_time_sec', sa.Integer(), nullable=False),
    sa.Column('driving_time_sec', sa.Integer(), nullable=False),
    sa.Column('priority_rank', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.UniqueConstraint('business_id', 'facility_id', name='uq_business_facility'),
)
sa.Index('ix_business_facility_links_business_id', schema.tables['business_facility_links'].c.business_id)
sa.Index('ix_business_facility_links_facility_id', schema.tables['business_facility_links'].c.facility_id)

sa.Table(
    'parking_spaces', schema,
    sa.Column('space_id', sa.String(length=36), primary_key=True),
    sa.Column('facility_id', sa.String(length=36), sa.ForeignKey('parking_facilities.facility_id', ondelete='CASCADE'), nullable=False),
    sa.Column('zone', sa.String(length=32), nullable=False),
    sa.Column('row_label', sa.String(length=32), nullable=False),
    sa.Column('slot_number', sa.String(length=32), nullable=False),
    sa.Column('vehicle_size_compatibility', sa.Enum('COMPACT', 'STANDARD', 'LARGE', name='vehiclesize'), nullable=False),
    sa.Column('occupancy_status', sa.Enum('AVAILABLE', 'RESERVED', 'OCCUPIED', 'BLOCKED', name='spaceoccupancy'), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.UniqueConstraint('facility_id', 'zone', 'row_label', 'slot_number', name='uq_facility_zone_row_slot'),
)
sa.Index('idx_spaces_fac_status', schema.tables['parking_spaces'].c.facility_id, schema.tables['parking_spaces'].c.occupancy_status)

sa.Table(
    'users', schema,
    sa.Column('user_id', sa.String(length=36), primary_key=True),
    sa.Column('business_id', sa.String(length=36), sa.ForeignKey('businesses.business_id', ondelete='SET NULL')),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('phone', sa.String(length=32), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('SUPER_ADMIN', 'BUSINESS_ADMIN', 'FACILITY_MANAGER', 'VALET', name='userrole'), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint('phone'),
)
sa.Index('ix_users_business_id', schema.tables['users'].c.business_id)
sa.Index('ix_users_email', schema.tables['users'].c.email, unique=True)

sa.Table(
    'vehicles', schema,
    sa.Column('vehicle_id', sa.String(length=36), primary_key=True),
    sa.Column('customer_id', sa.String(length=36), sa.ForeignKey('customers.customer_id', ondelete='CASCADE'), nullable=False),
    sa.Column('registration_number', sa.String(length=32), nullable=False),
    sa.Column('vehicle_model', sa.String(length=100), nullable=False),
    sa.Column('vehicle_type', sa.String(length=32), nullable=False),
    sa.Column('vehicle_size', sa.Enum('COMPACT', 'STANDARD', 'LARGE', name='vehiclesize'), nullable=False),
    sa.Column('vehicle_color', sa.String(length=32)),
    sa.Column('fuel_type', sa.String(length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint('customer_id', 'registration_number', name='uq_customer_vehicle_reg'),
)
sa.Index('ix_vehicles_customer_id', schema.tables['vehicles'].c.customer_id)
sa.Index('ix_vehicles_registration_number', schema.tables['vehicles'].c.registration_number)

sa.Table(
    'valet_sessions', schema,
    sa.Column('session_id', sa.String(length=36), primary_key=True),
    sa.Column('ticket_code', sa.String(length=24), nullable=False),
    sa.Column('customer_token', sa.String(length=64)),
    sa.Column('request_channel', sa.String(length=24), nullable=False, server_default='QR_WEB'),
    sa.Column('customer_id', sa.String(length=36), sa.ForeignKey('customers.customer_id'), nullable=False),
    sa.Column('vehicle_id', sa.String(length=36), sa.ForeignKey('vehicles.vehicle_id'), nullable=False),
    sa.Column('business_id', sa.String(length=36), sa.ForeignKey('businesses.business_id'), nullable=False),
    sa.Column('session_status', sa.Enum('REQUESTED', 'COLLECTION_ASSIGNED', 'RECEIVED', 'PARKING_ASSIGNED', 'PARKED', 'RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP', 'COMPLETED', 'CANCELLED', name='sessionstatus'), nullable=False),
    sa.Column('request_timestamp', sa.DateTime(timezone=True), nullable=False),
    sa.Column('collection_timestamp', sa.DateTime(timezone=True)),
    sa.Column('parking_timestamp', sa.DateTime(timezone=True)),
    sa.Column('retrieval_request_timestamp', sa.DateTime(timezone=True)),
    sa.Column('retrieval_start_timestamp', sa.DateTime(timezone=True)),
    sa.Column('vehicle_ready_timestamp', sa.DateTime(timezone=True)),
    sa.Column('handover_timestamp', sa.DateTime(timezone=True)),
    sa.Column('total_parking_duration_sec', sa.Integer()),
    sa.Column('total_retrieval_time_sec', sa.Integer()),
    sa.Column('estimated_retrieval_eta_sec', sa.Integer()),
    sa.Column('otp_hash', sa.String(length=128)),
    sa.Column('otp_expires_at', sa.DateTime(timezone=True)),
    sa.Column('otp_attempts', sa.Integer(), nullable=False),
    sa.Column('is_synthetic', sa.Boolean(), nullable=False),
)
sa.Index('idx_sessions_biz_status', schema.tables['valet_sessions'].c.business_id, schema.tables['valet_sessions'].c.session_status)
sa.Index('idx_sessions_cust_req', schema.tables['valet_sessions'].c.customer_id, schema.tables['valet_sessions'].c.request_timestamp)
sa.Index('ix_valet_sessions_customer_token', schema.tables['valet_sessions'].c.customer_token, unique=True)
sa.Index('ix_valet_sessions_ticket_code', schema.tables['valet_sessions'].c.ticket_code, unique=True)

sa.Table(
    'valet_staff', schema,
    sa.Column('valet_id', sa.String(length=36), primary_key=True),
    sa.Column('user_id', sa.String(length=36), sa.ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False),
    sa.Column('business_id', sa.String(length=36), sa.ForeignKey('businesses.business_id', ondelete='CASCADE'), nullable=False),
    sa.Column('employee_name', sa.String(length=120), nullable=False),
    sa.Column('joining_date', sa.Date(), nullable=False),
    sa.Column('experience_level', sa.String(length=16), nullable=False),
    sa.Column('availability_status', sa.Enum('OFF_DUTY', 'AVAILABLE', 'BUSY_COLLECTION', 'BUSY_RETRIEVAL', 'ON_BREAK', name='valetavailability'), nullable=False),
    sa.Column('current_facility_id', sa.String(length=36), sa.ForeignKey('parking_facilities.facility_id', ondelete='SET NULL')),
    sa.Column('current_lat', sa.Float()),
    sa.Column('current_lng', sa.Float()),
    sa.Column('gps_tracking_active', sa.Boolean(), nullable=False),
    sa.Column('active_assignment_count', sa.Integer(), nullable=False),
    sa.Column('avg_retrieval_seconds', sa.Float(), nullable=False),
    sa.Column('avg_rating', sa.Numeric(precision=3, scale=2), nullable=False),
    sa.UniqueConstraint('user_id'),
)
sa.Index('ix_valet_staff_availability_status', schema.tables['valet_staff'].c.availability_status)
sa.Index('ix_valet_staff_business_id', schema.tables['valet_staff'].c.business_id)

sa.Table(
    'notification_logs', schema,
    sa.Column('notification_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='SET NULL')),
    sa.Column('channel', sa.String(length=24), nullable=False),
    sa.Column('template_name', sa.String(length=64), nullable=False),
    sa.Column('external_message_id', sa.String(length=128)),
    sa.Column('delivery_status', sa.String(length=24), nullable=False),
    sa.Column('payload', sa.JSON(), nullable=False),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=False),
)
sa.Index('ix_notification_logs_session_id', schema.tables['notification_logs'].c.session_id)

sa.Table(
    'parking_assignments', schema,
    sa.Column('assignment_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('facility_id', sa.String(length=36), sa.ForeignKey('parking_facilities.facility_id'), nullable=False),
    sa.Column('space_id', sa.String(length=36), sa.ForeignKey('parking_spaces.space_id'), nullable=False),
    sa.Column('allocation_method', sa.String(length=32), nullable=False),
    sa.Column('allocation_score', sa.Float()),
    sa.Column('status', sa.Enum('RESERVED', 'OCCUPIED', 'RELEASED', 'CANCELLED', name='parkingassignmentstatus'), nullable=False),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('parking_confirmed_at', sa.DateTime(timezone=True)),
    sa.Column('released_at', sa.DateTime(timezone=True)),
)
sa.Index(
    'uq_active_session_assignment', schema.tables['parking_assignments'].c.session_id, unique=True,
    postgresql_where=sa.text("status IN ('RESERVED', 'OCCUPIED')"),
    sqlite_where=sa.text("status IN ('RESERVED', 'OCCUPIED')"),
)
sa.Index(
    'uq_active_space_assignment', schema.tables['parking_assignments'].c.space_id, unique=True,
    postgresql_where=sa.text("status IN ('RESERVED', 'OCCUPIED')"),
    sqlite_where=sa.text("status IN ('RESERVED', 'OCCUPIED')"),
)

sa.Table(
    'payments', schema,
    sa.Column('payment_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=8), nullable=False),
    sa.Column('payment_method', sa.String(length=24), nullable=False),
    sa.Column('payment_status', sa.String(length=24), nullable=False),
    sa.Column('paid_at', sa.DateTime(timezone=True)),
    sa.UniqueConstraint('session_id'),
)

sa.Table(
    'retrieval_reminders', schema,
    sa.Column('reminder_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('trigger_source', sa.String(length=24), nullable=False),
    sa.Column('sent_at', sa.DateTime(timezone=True)),
    sa.Column('cancelled_at', sa.DateTime(timezone=True)),
    sa.Column('cancelled_reason', sa.String(length=64)),
)
sa.Index('ix_retrieval_reminders_scheduled_for', schema.tables['retrieval_reminders'].c.scheduled_for)
sa.Index('ix_retrieval_reminders_session_id', schema.tables['retrieval_reminders'].c.session_id)

sa.Table(
    'reviews', schema,
    sa.Column('review_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('customer_id', sa.String(length=36), sa.ForeignKey('customers.customer_id'), nullable=False),
    sa.Column('business_id', sa.String(length=36), sa.ForeignKey('businesses.business_id'), nullable=False),
    sa.Column('overall_rating', sa.SmallInteger(), nullable=False),
    sa.Column('waiting_time_rating', sa.SmallInteger(), nullable=False),
    sa.Column('staff_behavior_rating', sa.SmallInteger(), nullable=False),
    sa.Column('vehicle_handling_rating', sa.SmallInteger(), nullable=False),
    sa.Column('communication_rating', sa.SmallInteger(), nullable=False),
    sa.Column('written_feedback', sa.Text()),
    sa.Column('sentiment_label', sa.Enum('POSITIVE', 'NEUTRAL', 'NEGATIVE', name='sentimentlabel')),
    sa.Column('review_timestamp', sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint('session_id'),
)
sa.Index('ix_reviews_business_id', schema.tables['reviews'].c.business_id)

sa.Table(
    'valet_assignments', schema,
    sa.Column('assignment_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('valet_id', sa.String(length=36), sa.ForeignKey('valet_staff.valet_id'), nullable=False),
    sa.Column('assignment_type', sa.Enum('COLLECTION', 'RETRIEVAL', name='valetassignmenttype'), nullable=False),
    sa.Column('assignment_method', sa.String(length=32), nullable=False),
    sa.Column('status', sa.Enum('ASSIGNED', 'ACCEPTED', 'REJECTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED', name='valetassignmentstatus'), nullable=False),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('accepted_at', sa.DateTime(timezone=True)),
    sa.Column('started_at', sa.DateTime(timezone=True)),
    sa.Column('completed_at', sa.DateTime(timezone=True)),
    sa.Column('estimated_duration_sec', sa.Integer()),
    sa.Column('rejection_reason', sa.Text()),
)
sa.Index('idx_va_valet_status', schema.tables['valet_assignments'].c.valet_id, schema.tables['valet_assignments'].c.status)
sa.Index('ix_valet_assignments_session_id', schema.tables['valet_assignments'].c.session_id)

sa.Table(
    'valet_tips', schema,
    sa.Column('tip_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('valet_id', sa.String(length=36), sa.ForeignKey('valet_staff.valet_id'), nullable=False),
    sa.Column('customer_id', sa.String(length=36), sa.ForeignKey('customers.customer_id'), nullable=False),
    sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=8), nullable=False),
    sa.Column('payment_method', sa.String(length=24), nullable=False),
    sa.Column('payment_status', sa.String(length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint('session_id'),
)
sa.Index('ix_valet_tips_valet_id', schema.tables['valet_tips'].c.valet_id)

sa.Table(
    'vehicle_inspections', schema,
    sa.Column('inspection_id', sa.String(length=36), primary_key=True),
    sa.Column('session_id', sa.String(length=36), sa.ForeignKey('valet_sessions.session_id', ondelete='CASCADE'), nullable=False),
    sa.Column('valet_id', sa.String(length=36), sa.ForeignKey('valet_staff.valet_id'), nullable=False),
    sa.Column('fuel_level_pct', sa.SmallInteger()),
    sa.Column('odometer_km', sa.Integer()),
    sa.Column('existing_damage_flag', sa.Boolean(), nullable=False),
    sa.Column('damage_notes', sa.Text()),
    sa.Column('photo_urls', sa.JSON(), nullable=False),
    sa.Column('inspected_at', sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint('session_id'),
)
