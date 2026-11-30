import type {
  CustomerBusinessInfo,
  CustomerReviewPayload,
  CustomerTicket,
} from './types';

const API_BASE = '/api/customer';

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers as Record<string, string> | undefined),
    },
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const msg = err?.detail?.message || err?.detail || `Request failed (${res.status})`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

export const customerApi = {
  getBusiness: (identifier: string) =>
    request<CustomerBusinessInfo>(`/business/${encodeURIComponent(identifier)}`),

  createRequest: (payload: {
    business_identifier: string;
    registration_number: string;
    vehicle_type: string;
    vehicle_model: string;
    vehicle_color?: string;
    customer_name?: string;
    customer_phone?: string;
  }) =>
    request<CustomerTicket>('/requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getTicket: (token: string) =>
    request<CustomerTicket>(`/tickets/${encodeURIComponent(token)}`),

  getTicketStatus: (token: string) =>
    request<CustomerTicket>(`/tickets/${encodeURIComponent(token)}/status`),

  requestRetrieval: (token: string) =>
    request<CustomerTicket>(`/tickets/${encodeURIComponent(token)}/retrieve`, {
      method: 'POST',
    }),

  verifyOtp: (token: string, otp: string) =>
    request<CustomerTicket>(`/tickets/${encodeURIComponent(token)}/verify-otp`, {
      method: 'POST',
      body: JSON.stringify({ otp }),
    }),

  submitReview: (token: string, payload: CustomerReviewPayload) =>
    request<{ review_id: string; ticket_code: string; sentiment_label: string }>(
      `/tickets/${encodeURIComponent(token)}/review`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
};
