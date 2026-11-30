import type { AuthUser } from './types';

const API_BASE = '/api/v1';

async function refreshAccessToken(): Promise<string | null> {
  const raw = localStorage.getItem('valetiq_auth');
  if (!raw) return null;
  const parsed = JSON.parse(raw) as AuthUser;
  if (!parsed.refresh_token) return null;

  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: parsed.refresh_token }),
  });
  if (!res.ok) {
    localStorage.removeItem('valetiq_auth');
    return null;
  }
  const updated = (await res.json()) as AuthUser;
  localStorage.setItem('valetiq_auth', JSON.stringify(updated));
  return updated.access_token;
}

async function request<T>(
  path: string,
  token?: string | null,
  options: RequestInit = {},
  allowRetry = true
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401 && token && allowRetry) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return request<T>(path, newToken, options, false);
    }
    window.dispatchEvent(new Event('valetiq:session-expired'));
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const msg = err?.detail?.message || err?.detail || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<AuthUser>('/auth/login', null, {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  getBusinesses: (token: string) => request<import('./types').BusinessItem[]>('/businesses', token),

  getBusinessQr: (token: string, businessId: string) =>
    request<{
      business_id: string;
      business_code: string;
      business_name: string;
      qr_token: string;
      qr_active: boolean;
      qr_url: string;
    }>(`/businesses/${businessId}/qr`, token),

  regenerateBusinessQr: (token: string, businessId: string) =>
    request<{
      business_id: string;
      business_code: string;
      business_name: string;
      qr_token: string;
      qr_active: boolean;
      qr_url: string;
    }>(`/businesses/${businessId}/qr/regenerate`, token, { method: 'POST' }),

  updateBusinessQrStatus: (token: string, businessId: string, qrActive: boolean) =>
    request<{
      business_id: string;
      business_code: string;
      business_name: string;
      qr_token: string;
      qr_active: boolean;
      qr_url: string;
    }>(`/businesses/${businessId}/qr/status`, token, {
      method: 'PATCH',
      body: JSON.stringify({ qr_active: qrActive }),
    }),

  updateBusinessConfig: (token: string, businessId: string, payload: Record<string, unknown>) =>
    request(`/businesses/${businessId}/config`, token, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  setAdminPin: (token: string, businessId: string, newPin: string) =>
    request(`/businesses/${businessId}/admin-pin`, token, {
      method: 'PUT',
      body: JSON.stringify({ new_pin: newPin }),
    }),

  getLiveSummary: (token: string, businessId?: string | null) =>
    request<import('./types').LiveSummary>(
      `/analytics/live-summary${businessId ? `?business_id=${businessId}` : ''}`,
      token
    ),

  getHistoricalSummary: (token: string, businessId?: string | null) =>
    request<import('./types').HistoricalSummary>(
      `/analytics/historical${businessId ? `?business_id=${businessId}` : ''}`,
      token
    ),

  getSessions: (token: string, businessId?: string | null) =>
    request<import('./types').ValetSessionItem[]>(
      `/sessions${businessId ? `?business_id=${businessId}` : ''}`,
      token
    ),

  createSession: (
    token: string,
    payload: {
      business_id: string;
      registration_number: string;
      vehicle_model: string;
      vehicle_type: string;
      vehicle_size: string;
      vehicle_color?: string;
      customer_name?: string;
      customer_phone?: string;
    }
  ) =>
    request<import('./types').ValetSessionItem>('/sessions', token, {
      method: 'POST',
      body: JSON.stringify({ ...payload, channel: 'ADMIN_DESK' }),
    }),

  updateSession: (
    token: string,
    sessionId: string,
    payload: {
      registration_number?: string;
      vehicle_model?: string;
      vehicle_type?: string;
      vehicle_color?: string;
      customer_name?: string;
      customer_phone?: string;
    }
  ) =>
    request<import('./types').ValetSessionItem>(`/sessions/${sessionId}`, token, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  cancelSession: (token: string, sessionId: string, reason: string) =>
    request<import('./types').ValetSessionItem>(`/sessions/${sessionId}/cancel`, token, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  overrideSlot: (token: string, sessionId: string, new_space_id: string, reason: string) =>
    request(`/sessions/${sessionId}/override-slot`, token, {
      method: 'POST',
      body: JSON.stringify({ new_space_id, reason }),
    }),

  getFacilitySpaces: (token: string, facilityId: string, availableOnly = true) =>
    request<import('./types').SpaceItem[]>(
      `/facilities/${facilityId}/spaces?available_only=${availableOnly}`,
      token
    ),

  adminRetrieve: (token: string, sessionId: string, reason: string) =>
    request(`/sessions/${sessionId}/admin-retrieve`, token, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  advanceRetrievalProgress: (token: string, sessionId: string, stage: 'RETRIEVING' | 'ON_THE_WAY' | 'READY_FOR_PICKUP') =>
    request(`/sessions/${sessionId}/retrieval-progress`, token, {
      method: 'POST',
      body: JSON.stringify({ stage }),
    }),

  adminOverrideHandover: (token: string, sessionId: string, admin_pin: string, override_reason: string) =>
    request(`/sessions/${sessionId}/admin-override-handover`, token, {
      method: 'POST',
      body: JSON.stringify({ admin_pin, override_reason }),
    }),

  getFacilities: (token: string, businessId?: string | null) =>
    request<import('./types').FacilityOccupancy[]>(
      `/facilities${businessId ? `?business_id=${businessId}` : ''}`,
      token
    ),

  bulkAddSpaces: (
    token: string,
    facilityId: string,
    payload: { zone: string; row_label: string; start_slot: number; end_slot: number; vehicle_size_compatibility: string }
  ) =>
    request<{ created_count: number }>(`/facilities/${facilityId}/spaces/bulk`, token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getValets: (token: string, businessId?: string | null) =>
    request<import('./types').ValetItem[]>(
      `/valets${businessId ? `?business_id=${businessId}` : ''}`,
      token
    ),

  predictDemand: (
    token: string,
    payload: { business_id: string; business_type: string; hour: number; day_of_week: number; is_weekend: boolean }
  ) =>
    request<{ expected_30m: number; expected_60m: number; expected_120m: number; model_source: string }>(
      '/ml/predict/demand',
      token,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
};
