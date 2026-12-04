import type { AuthUser } from './types';

const API_BASE = '/api/v1';

export class CommandApiError extends Error {
  status: number;
  code?: string;
  retryAfterSec?: number;
  requestId?: string | null;

  constructor(
    message: string,
    status: number,
    options?: { code?: string; retryAfterSec?: number; requestId?: string | null }
  ) {
    super(message);
    this.name = 'CommandApiError';
    this.status = status;
    this.code = options?.code;
    this.retryAfterSec = options?.retryAfterSec;
    this.requestId = options?.requestId;
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  get isTransient(): boolean {
    return this.status === 0 || this.status === 429 || this.status === 502 || this.status === 503 || this.status === 504;
  }
}

let refreshInFlight: Promise<string | null> | null = null;
let logoutEpoch = 0;

export function notifyCommandLogout(): void {
  logoutEpoch += 1;
  refreshInFlight = null;
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;

  const startEpoch = logoutEpoch;
  refreshInFlight = (async () => {
    try {
      const raw = localStorage.getItem('valetiq_auth');
      if (!raw) return null;
      const parsed = JSON.parse(raw) as AuthUser;
      if (!parsed.refresh_token) return null;

      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: parsed.refresh_token }),
      });

      if (logoutEpoch !== startEpoch) {
        return null;
      }

      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          localStorage.removeItem('valetiq_auth');
        }
        return null;
      }

      const updated = (await res.json()) as AuthUser;
      if (logoutEpoch !== startEpoch) {
        return null;
      }
      localStorage.setItem('valetiq_auth', JSON.stringify(updated));
      return updated.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

async function request<T>(
  path: string,
  token?: string | null,
  options: RequestInit = {},
  allowRetry?: boolean
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const canRetryAfterRefresh = allowRetry ?? (method === 'GET' || method === 'HEAD' || method === 'PUT');

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new CommandApiError('Network connection unavailable.', 0, { code: 'NETWORK_ERROR' });
  }

  if (res.status === 401 && token && canRetryAfterRefresh) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return request<T>(path, newToken, options, false);
    }
    window.dispatchEvent(new Event('valetiq:session-expired'));
  }

  if (!res.ok) {
    const requestId = res.headers.get('X-Request-ID');
    const retryAfterRaw = res.headers.get('Retry-After');
    const retryAfterSec = retryAfterRaw ? Number.parseInt(retryAfterRaw, 10) : undefined;
    const err = await res.json().catch(() => ({}));
    const detail = err?.detail;
    const code = typeof detail === 'object' && detail?.code ? String(detail.code) : undefined;
    const msg =
      typeof detail === 'string'
        ? detail
        : detail?.message
        ? String(detail.message)
        : Array.isArray(detail) && detail[0]?.msg
        ? String(detail[0].msg)
        : `HTTP ${res.status}`;
    throw new CommandApiError(msg, res.status, {
      code,
      retryAfterSec: Number.isFinite(retryAfterSec) ? retryAfterSec : undefined,
      requestId,
    });
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<AuthUser>('/auth/login', null, {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  getMe: (token: string) =>
    request<{
      user_id: string;
      email: string;
      phone: string;
      role: AuthUser['role'];
      business_id: string | null;
      is_active: boolean;
    }>('/auth/me', token),

  logout: (token: string) =>
    request<void>('/auth/logout', token, { method: 'POST' }, false),

  createWsTicket: (token: string, businessId: string) =>
    request<{ ticket: string; expires_in: number; protocol: string }>('/ws-ticket', token, {
      method: 'POST',
      body: JSON.stringify({ scope: 'admin', business_id: businessId }),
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

  setAdminPin: (
    token: string,
    businessId: string,
    newPin: string,
    reason = 'Approved credential update',
    currentPin?: string
  ) =>
    request<{ business_id: string; admin_pin_configured: boolean }>(
      `/businesses/${businessId}/admin-pin`,
      token,
      {
        method: 'PUT',
        body: JSON.stringify({
          new_pin: newPin,
          reason,
          ...(currentPin ? { current_pin: currentPin } : {}),
        }),
      }
    ),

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
    },
    idempotencyKey?: string
  ) =>
    request<import('./types').ValetSessionItem>('/sessions', token, {
      method: 'POST',
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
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
    payload: { business_id: string; business_type?: string; hour?: number; day_of_week?: number; is_weekend?: boolean }
  ) =>
    request<{
      status?: 'available' | 'unavailable';
      expected_30m: number | null;
      expected_60m: number | null;
      expected_120m: number | null;
      model_source: string;
      model_version?: string | null;
      feature_schema_version?: string | null;
      feature_as_of?: string | null;
      predicted_at?: string | null;
      reason?: string | null;
    }>('/ml/predict/demand', token, { method: 'POST', body: JSON.stringify(payload) }),

  getMlStatus: (token: string) =>
    request<import('./types').MlStatusResponse>('/ml/status', token),

  predictRetrievalTime: (
    token: string,
    payload: { session_id?: string; walking_time_sec?: number; driving_time_sec?: number }
  ) =>
    request<import('./types').RetrievalEtaResponse>('/ml/predict/retrieval-time', token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getOptimizeShadow: (token: string, businessId?: string | null) =>
    request<import('./types').OptimizeShadowResponse>(
      `/optimize/shadow${businessId ? `?business_id=${encodeURIComponent(businessId)}` : ''}`,
      token
    ),

  getPlatformHealth: (token: string) =>
    request<import('./types').PlatformHealthResponse>('/platform/health', token),

  getWarehouseAnalytics: (
    token: string,
    params: {
      start_date?: string;
      end_date?: string;
      business_id?: string | null;
      facility_id?: string | null;
      source?: 'operational' | 'synthetic';
    }
  ) => {
    const qs = new URLSearchParams();
    if (params.start_date) qs.set('start_date', params.start_date);
    if (params.end_date) qs.set('end_date', params.end_date);
    if (params.business_id) qs.set('business_id', params.business_id);
    if (params.facility_id) qs.set('facility_id', params.facility_id);
    if (params.source) qs.set('source', params.source);
    const query = qs.toString();
    return request<import('./types').WarehouseAnalyticsResponse>(
      `/analytics/warehouse${query ? `?${query}` : ''}`,
      token
    );
  },

  getAnalyticsReviews: (
    token: string,
    params: {
      start_date?: string;
      end_date?: string;
      business_id?: string | null;
      limit?: number;
      offset?: number;
    }
  ) => {
    const qs = new URLSearchParams();
    if (params.start_date) qs.set('start_date', params.start_date);
    if (params.end_date) qs.set('end_date', params.end_date);
    if (params.business_id) qs.set('business_id', params.business_id);
    if (params.limit != null) qs.set('limit', String(params.limit));
    if (params.offset != null) qs.set('offset', String(params.offset));
    const query = qs.toString();
    return request<import('./types').AnalyticsReviewsResponse>(
      `/analytics/reviews${query ? `?${query}` : ''}`,
      token
    );
  },

  retryAssignment: (token: string, sessionId: string) =>
    request(`/sessions/${sessionId}/retry-assignment`, token, { method: 'POST' }),

  manageCustomerCredential: (
    token: string,
    sessionId: string,
    payload: { action: 'rotate' | 'revoke'; reason: string; admin_pin: string }
  ) =>
    request<{ action: string; customer_token: string | null }>(
      `/sessions/${sessionId}/customer-credential`,
      token,
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  fetchPrivateMediaBlobUrl: async (token: string, photoUrl: string): Promise<string> => {
    const res = await fetch(photoUrl, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      throw new CommandApiError(`Unable to load inspection photo (${res.status})`, res.status);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};
