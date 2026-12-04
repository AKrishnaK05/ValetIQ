export type GuestThemeMode = 'charcoal' | 'porcelain';

export interface CustomerBusinessInfo {
  business_id: string;
  business_code: string;
  business_name: string;
  business_type: string;
  address: string;
  operating_hours?: Record<string, unknown>;
  pricing_configuration?: {
    mode?: string;
    flat_fee?: number;
    currency?: string;
  };
  qr_active?: boolean;
}

export interface CustomerTicket {
  customer_token?: string;
  ticket_code: string;
  session_status: string;
  retrieval_on_the_way?: boolean;
  request_channel?: string;
  business: {
    business_name: string;
    business_type: string;
    address: string;
  };
  vehicle: {
    registration_number: string;
    vehicle_model: string;
    vehicle_type: string;
    vehicle_color: string | null;
    vehicle_size: string;
  };
  customer_name?: string | null;
  parking_location?: {
    facility_name: string;
    facility_address?: string;
    zone?: string;
    row?: string;
    slot_number?: string;
    assignment_status?: string;
  } | null;
  assigned_valet?: {
    employee_name: string;
    assignment_type: string;
    assignment_status: string;
    estimated_duration_sec: number | null;
  } | null;
  estimated_retrieval_eta_sec: number | null;
  timestamps: {
    request_timestamp: string;
    collection_timestamp: string | null;
    parking_timestamp: string | null;
    retrieval_request_timestamp: string | null;
    retrieval_start_timestamp: string | null;
    vehicle_ready_timestamp: string | null;
    handover_timestamp: string | null;
  };
  handover_verification: {
    otp_required: boolean;
    otp_code?: string | null;
    otp_expires_at: string | null;
    otp_attempts_remaining: number;
    otp_locked: boolean;
  };
  review_submitted: boolean;
}

export interface CustomerHandoverCodeResponse {
  otp: string;
  expires_at: string;
}

export interface CustomerNotificationItem {
  notification_id: string;
  template: string;
  sent_at: string;
}

export interface CustomerWsTicketResponse {
  ticket: string;
  expires_in: number;
  protocol: string;
}

export interface CustomerReviewPayload {
  overall_rating: number;
  waiting_time_rating: number;
  staff_behavior_rating: number;
  vehicle_handling_rating: number;
  communication_rating: number;
  written_feedback?: string;
}

export interface CreateValetRequestPayload {
  business_identifier: string;
  registration_number: string;
  vehicle_type: string;
  vehicle_model: string;
  vehicle_color?: string;
  customer_name?: string;
  customer_phone?: string;
}
