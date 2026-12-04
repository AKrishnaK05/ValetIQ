export interface AuthUser {
  access_token: string;
  refresh_token: string;
  role: 'SUPER_ADMIN' | 'BUSINESS_ADMIN' | 'FACILITY_MANAGER' | 'VALET';
  business_id: string | null;
  user_id: string;
}

export interface LiveSummary {
  business_id: string | null;
  vehicles_parked: number;
  pending_collections: number;
  active_retrievals: number;
  available_valets: number;
  parking_occupancy_pct: number;
  sessions_by_status: Record<string, number>;
  valets_by_status: Record<string, number>;
  spaces_by_status: Record<string, number>;
}

export interface HistoricalSummary {
  completed_sessions: number;
  avg_parking_minutes: number;
  avg_retrieval_minutes: number;
  review_count: number;
  avg_overall_rating: number;
  tip_count: number;
  total_tips_inr: number;
}

export interface ValetSessionItem {
  session_id: string;
  ticket_code: string;
  customer_id: string;
  customer_name: string | null;
  customer_phone: string | null;
  vehicle_id: string;
  registration_number: string | null;
  vehicle_model: string | null;
  vehicle_type?: string | null;
  vehicle_size: string | null;
  vehicle_color?: string | null;
  request_channel?: string;
  business_id: string;
  session_status: string;
  request_timestamp: string;
  parking_timestamp: string | null;
  estimated_retrieval_eta_sec: number | null;
  total_parking_duration_sec: number | null;
  total_retrieval_time_sec: number | null;
  inspection_photo_urls?: string[];
  parking_location: {
    facility_id: string;
    facility_name: string;
    space_id: string;
    zone: string;
    row: string;
    slot_number: string;
  } | null;
}

export interface FacilityOccupancy {
  facility_id: string;
  facility_name: string;
  facility_status: string;
  total_spaces: number;
  available_spaces: number;
  reserved_spaces: number;
  occupied_spaces: number;
  blocked_spaces: number;
  occupancy_pct: number;
  distance_meters?: number;
  base_hourly_cost?: number;
  priority_rank?: number;
}

export interface ValetItem {
  valet_id: string;
  business_id: string;
  employee_name: string;
  experience_level: string;
  availability_status: string;
  active_assignment_count: number;
  gps_tracking_active: boolean;
  current_lat: number | null;
  current_lng: number | null;
  avg_rating: number;
}

export interface SpaceItem {
  space_id: string;
  facility_id: string;
  zone: string;
  row_label: string;
  slot_number: string;
  vehicle_size_compatibility: string;
  occupancy_status: string;
}

export interface BusinessItem {
  business_id: string;
  business_code: string;
  business_name: string;
  business_type: string;
  address: string;
  pricing_configuration: Record<string, unknown>;
  reminder_config: {
    enabled: boolean;
    default_delay_minutes: number;
    use_ml_prediction: boolean;
  };
}

export type PlatformDependencyState =
  | 'healthy'
  | 'starting'
  | 'degraded'
  | 'unavailable'
  | 'unknown'
  | 'not_configured';

export interface PlatformHealthResponse {
  version: number;
  observed_at: string;
  database: PlatformDependencyState;
  redis: PlatformDependencyState;
  kafka: PlatformDependencyState;
  warehouse?: {
    status: PlatformDependencyState;
    published?: {
      run_id?: string | null;
      published_at?: string | null;
    } | null;
    last_run?: {
      outcome?: string | null;
      diagnostic_codes?: string[];
      dataset?: string | null;
      source_topic?: string | null;
      quality_counts?: Record<string, number> | null;
      reconciliation_inventory?: Record<string, number> | null;
    } | null;
  };
  relay?: {
    status: PlatformDependencyState;
    [key: string]: unknown;
  };
  spark?: {
    status: PlatformDependencyState;
    input_rows?: number | null;
    processed_rows_per_second?: number | null;
    offsets?: Record<string, unknown> | null;
    batch?: {
      batch_id?: string | number | null;
      received?: number | null;
      validated?: number | null;
      quarantined?: number | null;
      duplicates?: number | null;
      offset_replays?: number | null;
      processing_duration_seconds?: number | null;
      operational_validated?: number | null;
      synthetic_validated?: number | null;
      last_operational_ingested_at?: string | null;
      latest_operational_event_timestamp?: string | null;
    } | null;
  };
  outbox: {
    pending: number;
    terminal: number;
    retry_count: number;
    legacy_unconfirmed: number;
    last_confirmed_publication_at: string | null;
    oldest_pending_age_seconds: number | null;
  };
}

export interface WarehouseAnalyticsResponse {
  source: 'operational' | 'synthetic';
  business_id: string | null;
  facility_id: string | null;
  start_at: string;
  end_at: string;
  published_at: string | null;
  quality_status: string | null;
  retrieval_sla_seconds?: number;
  arrivals_hourly: Array<{
    period: string;
    sessions: number;
    completed: number;
    cancelled: number;
  }>;
  retrieval: {
    demand: number;
    eligible: number;
    outstanding: number;
    mean_seconds: number | null;
    median_seconds: number | null;
    p90_seconds: number | null;
    p95_seconds: number | null;
    delayed: number;
    sla_compliance: number | null;
  };
  retrieval_daily: Array<{
    date: string;
    demand: number;
    eligible: number;
    delayed: number;
    sla_compliance: number | null;
  }>;
  workforce: Array<{
    task_type: string;
    assigned: number;
    completed: number;
    mean_task_seconds: number | null;
  }> | null;
  staffing: Array<{
    availability: string;
    staff_count: number;
  }> | null;
  reviews: {
    review_count: number;
    overall: number | null;
    waiting_time: number | null;
    staff_behavior: number | null;
    vehicle_handling: number | null;
    communication: number | null;
  } | null;
  reviews_daily: Array<{
    date: string;
    review_count: number;
    overall: number | null;
  }> | null;
  parking: Array<{
    facility_id: string;
    assignments: number;
    observed_occupied_space_seconds: number;
  }> | null;
  network_capacity?: Array<{
    observed_at: string;
    facility_id: string;
    nominal_capacity?: number;
    allocatable: number;
    utilization: number | null;
  }> | null;
}

export interface AnalyticsReviewItem {
  review_id: string;
  session_id: string;
  business_id: string;
  facility_id: string | null;
  reviewed_at: string;
  overall_rating: number;
  waiting_time_rating: number;
  staff_behavior_rating: number;
  vehicle_handling_rating: number;
  communication_rating: number;
  retrieval_seconds: number | null;
}

export interface AnalyticsReviewsResponse {
  items: AnalyticsReviewItem[];
  next_offset: number | null;
  limit: number;
  offset: number;
  start_at: string;
  end_at: string;
  source: string;
  published_at: string | null;
  quality_status: string | null;
}

export interface MlStatusResponse {
  feature_schema_version?: string;
  advisory_estimators?: string[];
  research_only_models?: boolean;
  optimization_mode?: string;
  counters?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface RetrievalEtaResponse {
  status?: 'available' | 'unavailable';
  estimated_minutes: number | null;
  p90_upper_minutes: number | null;
  prediction_interval: unknown;
  session_id?: string | null;
  model_source: string;
  model_version?: string | null;
  feature_schema_version?: string | null;
  predicted_at?: string | null;
  reason?: string | null;
}

export interface OptimizeShadowResponse {
  source: string;
  business_id: string;
  observed_at: string;
  advisory_only: boolean;
  parking: Array<{
    session_id?: string;
    candidate_facility_id?: string | null;
    candidate_space_id?: string | null;
    [key: string]: unknown;
  }>;
  dispatch: Array<{
    session_id?: string;
    assignment_id?: string;
    candidate_valet_id?: string | null;
    [key: string]: unknown;
  }>;
}
