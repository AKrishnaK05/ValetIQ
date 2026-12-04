import type {
  CreateValetRequestPayload,
  CustomerBusinessInfo,
  CustomerHandoverCodeResponse,
  CustomerNotificationItem,
  CustomerReviewPayload,
  CustomerTicket,
  CustomerWsTicketResponse,
} from '../types/guest';

const API_BASE = '/api/customer';

export class GuestApiError extends Error {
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
    this.name = 'GuestApiError';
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

async function request<T>(
  path: string,
  options: RequestInit & { bearerToken?: string } = {}
): Promise<T> {
  const { bearerToken, headers, ...rest } = options;
  const reqHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(headers as Record<string, string> | undefined),
  };
  if (bearerToken) {
    reqHeaders['Authorization'] = `Bearer ${bearerToken}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...rest,
      headers: reqHeaders,
    });
  } catch {
    throw new GuestApiError('Network connection unavailable. Please check your signal and retry.', 0, {
      code: 'NETWORK_ERROR',
    });
  }

  if (!res.ok) {
    const requestId = res.headers.get('X-Request-ID');
    const retryAfterRaw = res.headers.get('Retry-After');
    const retryAfterSec = retryAfterRaw ? Number.parseInt(retryAfterRaw, 10) : undefined;
    const body = await res.json().catch(() => ({}));
    const detail = body?.detail;
    const code = typeof detail === 'object' && detail?.code ? String(detail.code) : undefined;
    let message = `Unable to complete request (${res.status})`;
    if (typeof detail === 'string') {
      message = detail;
    } else if (typeof detail === 'object' && detail?.message) {
      message = String(detail.message);
    } else if (Array.isArray(detail) && detail[0]?.msg) {
      message = String(detail[0].msg);
    }
    throw new GuestApiError(message, res.status, {
      code,
      retryAfterSec: Number.isFinite(retryAfterSec) ? retryAfterSec : undefined,
      requestId,
    });
  }

  return res.json() as Promise<T>;
}

export function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `viq-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}`;
}

export const customerApi = {
  getBusiness: (identifier: string) =>
    request<CustomerBusinessInfo>(`/business/${encodeURIComponent(identifier)}`),

  createRequest: (payload: CreateValetRequestPayload, idempotencyKey: string) =>
    request<CustomerTicket>('/requests', {
      method: 'POST',
      headers: { 'Idempotency-Key': idempotencyKey },
      body: JSON.stringify(payload),
    }),

  getTicket: (token: string) =>
    request<CustomerTicket>('/ticket', { bearerToken: token }),

  getTicketStatus: (token: string) =>
    request<CustomerTicket>('/ticket/status', { bearerToken: token }),

  getTicketNotifications: (token: string) =>
    request<CustomerNotificationItem[]>('/ticket/notifications', { bearerToken: token }),

  requestRetrieval: (token: string) =>
    request<CustomerTicket>('/ticket/retrieve', {
      method: 'POST',
      bearerToken: token,
    }),

  getHandoverCode: (token: string) =>
    request<CustomerHandoverCodeResponse>('/ticket/handover-code', { bearerToken: token }),

  submitReview: (token: string, payload: CustomerReviewPayload) =>
    request<{ review_id: string; ticket_code: string; sentiment_label: string }>('/ticket/review', {
      method: 'POST',
      bearerToken: token,
      body: JSON.stringify(payload),
    }),

  createWsTicket: (token: string) =>
    request<CustomerWsTicketResponse>('/ws-ticket', {
      method: 'POST',
      bearerToken: token,
    }),
};
