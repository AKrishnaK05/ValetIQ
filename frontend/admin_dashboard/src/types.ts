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
