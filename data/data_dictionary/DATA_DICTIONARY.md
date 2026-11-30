# ValetIQ Synthetic Dataset — Data Dictionary

> **Provenance Notice:** Every generated table includes `is_synthetic = True`. Records are produced by ValetIQ's seeded discrete-event simulator (`data_generation/generate_dataset.py`) calibrated with seasonal meteorological and urban hourly demand profiles—never presented as real-world customer observations.

## Master Entities
- **`businesses`**: Participating venues (`business_id`, `business_code`, `business_name`, `business_type`, `location`, `latitude`, `longitude`, `operating_hours`, `pricing_configuration`, `reminder_config`, `daily_base_demand`, `is_synthetic`).
- **`parking_facilities`**: Remote parking lots (`facility_id`, `facility_name`, `location`, `latitude`, `longitude`, `distance_from_business`, `capacity`, `operating_hours`, `parking_cost`, `facility_status`, `is_synthetic`).
- **`business_facility_links`**: Many-to-many distance/time/priority mapping between businesses and remote facilities (`link_id`, `business_id`, `facility_id`, `distance_meters`, `walking_time_sec`, `driving_time_sec`, `priority_rank`, `is_active`).
- **`parking_spaces`**: Individual parking slots (`space_id`, `facility_id`, `zone`, `row`, `slot_number`, `vehicle_size_compatibility`, `occupancy_status`, `is_synthetic`).
- **`valet_staff`**: Valet employees (`valet_id`, `business_id`, `employee_name`, `joining_date`, `experience_level`, `shift_type`, `availability_status`, `performance_metrics`, `is_synthetic`).
- **`customers`**: Synthetic customer profiles (`customer_id`, `customer_name`, `phone_number`, `registration_date`, `customer_type`, `customer_segment`, `is_synthetic`).
- **`vehicles`**: Synthetic vehicles (`vehicle_id`, `customer_id`, `registration_number`, `vehicle_model`, `vehicle_type`, `vehicle_size`, `fuel_type`, `is_synthetic`).
- **`weather_daily`**: Daily weather & traffic multipliers (`date`, `city`, `weather_condition`, `temp_c`, `precipitation_mm`, `traffic_congestion_index`, `demand_multiplier`, `retrieval_delay_multiplier`, `data_origin`, `is_synthetic`).

## Operational & Event Tables
- **`valet_sessions`**: Complete vehicle lifecycle (`session_id`, `ticket_code`, `customer_id`, `vehicle_id`, `business_id`, `request_timestamp` .. `handover_timestamp`, `session_status`, `total_parking_duration`, `total_retrieval_time`, `weather_condition`, `is_peak_hour`, `is_synthetic`).
- **`parking_assignments`**: Slot-level occupancy intervals (`assignment_id`, `session_id`, `facility_id`, `space_id`, `assigned_at`, `parking_confirmed_at`, `released_at`, `allocation_method`, `is_synthetic`). Guaranteed zero overlapping intervals per `space_id`.
- **`valet_assignments`**: Collection & retrieval task dispatches (`assignment_id`, `session_id`, `valet_id`, `assignment_type`, `assigned_at`, `started_at`, `completed_at`, `estimated_duration`, `actual_duration`, `is_synthetic`).
- **`payments`**: Session billing records (`payment_id`, `session_id`, `amount`, `currency`, `payment_method`, `payment_status`, `paid_at`, `is_synthetic`).
- **`notification_logs`**: WhatsApp customer alerts & reminder cancellations (`notification_id`, `session_id`, `channel`, `template_name`, `delivery_status`, `sent_at`, `is_synthetic`).
- **`reviews`**: Causal post-handover ratings & feedback (`review_id`, `session_id` unique, `customer_id`, `business_id`, `overall_rating`, `waiting_time_rating`, `staff_behavior_rating`, `vehicle_handling_rating`, `communication_rating`, `written_feedback`, `sentiment_label`, `review_timestamp`, `is_synthetic`).
- **`operational_events`**: Streaming event log (`event_id`, `session_id`, `event_type`, `event_timestamp`, `event_metadata`, `source_system`, `is_duplicate_injected`, `is_late_arriving`, `is_synthetic`).
