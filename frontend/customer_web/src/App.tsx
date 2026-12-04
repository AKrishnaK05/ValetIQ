import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { GuestBrandMark } from './design-system/GuestBrandMark';
import { DigitalPassView } from './features/digital-pass/DigitalPassView';
import { OnboardingView } from './features/onboarding/OnboardingView';
import {
  VehicleRegistrationView,
  type VehicleRegistrationDraft,
} from './features/vehicle-registration/VehicleRegistrationView';
import { useGuestNotifications } from './hooks/useGuestNotifications';
import { useGuestRealtime } from './hooks/useGuestRealtime';
import {
  customerApi,
  generateIdempotencyKey,
  GuestApiError,
} from './services/customerApi';
import {
  clearGuestSession,
  readGuestSession,
  writeGuestSession,
} from './services/guestSessionStorage';
import type {
  CreateValetRequestPayload,
  CustomerBusinessInfo,
  CustomerNotificationItem,
  CustomerReviewPayload,
  CustomerTicket,
  GuestThemeMode,
} from './types/guest';

type GuestScreen = 'onboarding' | 'registration' | 'pass';

const THEME_STORAGE_KEY = 'valetiq_guest_theme';

function readInitialTheme(): GuestThemeMode {
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    return raw === 'porcelain' ? 'porcelain' : 'charcoal';
  } catch {
    return 'charcoal';
  }
}

function extractBusinessIdentifier(): string | null {
  const path = window.location.pathname;
  const match = path.match(/\/valet\/([^/]+)/);
  if (match && match[1]) {
    return decodeURIComponent(match[1]);
  }
  const params = new URLSearchParams(window.location.search);
  return params.get('biz') || params.get('business');
}

const EMPTY_DRAFT: VehicleRegistrationDraft = {
  registrationNumber: '',
  vehicleType: 'SEDAN',
  vehicleModel: '',
  vehicleColor: '',
  customerName: '',
  customerPhone: '',
};

export default function App() {
  const [theme, setTheme] = useState<GuestThemeMode>(readInitialTheme);
  const [screen, setScreen] = useState<GuestScreen>('onboarding');
  const [business, setBusiness] = useState<CustomerBusinessInfo | null>(null);
  const [businessLoading, setBusinessLoading] = useState(true);
  const [businessError, setBusinessError] = useState<string | null>(null);
  const [businessTransient, setBusinessTransient] = useState(false);

  const [token, setToken] = useState<string | null>(() => readGuestSession()?.token || null);
  const [ticket, setTicket] = useState<CustomerTicket | null>(null);
  const [notifications, setNotifications] = useState<CustomerNotificationItem[]>([]);
  const [draft, setDraft] = useState<VehicleRegistrationDraft>(EMPTY_DRAFT);
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [credentialNotice, setCredentialNotice] = useState<string | null>(null);

  const idempotencyRef = useRef<{ signature: string; key: string } | null>(null);
  const businessIdentifier = useMemo(() => extractBusinessIdentifier(), []);

  useEffect(() => {
    document.documentElement.setAttribute('data-guest-theme', theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const realtimeActive = Boolean(
    token && ticket && ticket.session_status !== 'COMPLETED' && ticket.session_status !== 'CANCELLED'
  );

  const refreshRef = useRef<() => Promise<void>>(async () => {});
  const realtime = useGuestRealtime({
    token,
    active: realtimeActive,
    onRefresh: () => refreshRef.current(),
  });

  const { permission: notifPermission, requestPermission } = useGuestNotifications(
    ticket?.session_status,
    ticket?.ticket_code
  );

  const loadBusiness = useCallback(async () => {
    if (!businessIdentifier) {
      setBusinessLoading(false);
      setBusinessError('No venue QR identifier found in URL.');
      setBusinessTransient(false);
      return;
    }
    setBusinessLoading(true);
    setBusinessError(null);
    setBusinessTransient(false);
    try {
      const biz = await customerApi.getBusiness(businessIdentifier);
      setBusiness(biz);
    } catch (err) {
      if (err instanceof GuestApiError) {
        setBusinessError(err.message);
        setBusinessTransient(err.isTransient);
      } else {
        setBusinessError('Unable to reach venue concierge service.');
        setBusinessTransient(true);
      }
    } finally {
      setBusinessLoading(false);
    }
  }, [businessIdentifier]);

  const refreshTicket = useCallback(
    async (activeToken?: string) => {
      const tok = activeToken || token;
      if (!tok) return;
      try {
        const updated = await customerApi.getTicket(tok);
        setTicket(updated);
        setScreen('pass');
        setActionError(null);
        realtime.markSynced();
        if (updated.session_status === 'CANCELLED') {
          clearGuestSession();
        }
        try {
          const notes = await customerApi.getTicketNotifications(tok);
          setNotifications(notes);
        } catch {
          // Notifications list is supplementary
        }
      } catch (err) {
        if (err instanceof GuestApiError && err.isUnauthorized) {
          clearGuestSession();
          setToken(null);
          setTicket(null);
          setCredentialNotice('Your previous valet pass expired or was revoked. Start a new request or contact the valet desk.');
          setScreen('onboarding');
          return;
        }
        realtime.markUnavailable();
        setActionError(
          err instanceof Error ? err.message : 'Temporary connection issue. Showing last confirmed status.'
        );
      }
    },
    [token, realtime]
  );

  refreshRef.current = () => refreshTicket();

  useEffect(() => {
    let active = true;
    async function init() {
      const stored = readGuestSession();
      if (stored?.token) {
        try {
          const restored = await customerApi.getTicket(stored.token);
          if (!active) return;
          if (restored.session_status === 'COMPLETED' && restored.review_submitted) {
            clearGuestSession();
            setToken(null);
          } else {
            setToken(stored.token);
            setTicket(restored);
            setScreen('pass');
            realtime.markSynced();
            setBusinessLoading(false);
            return;
          }
        } catch (err) {
          if (!active) return;
          if (err instanceof GuestApiError && err.isUnauthorized) {
            clearGuestSession();
            setToken(null);
            setCredentialNotice('Your previous valet pass expired or was revoked. Start a new request or contact the valet desk.');
          } else {
            // Preserve valid saved credential during transient network/503 error
            realtime.markUnavailable();
            setBusinessLoading(false);
            setActionError(
              err instanceof Error ? err.message : 'Unable to reach server. Tap Retry when signal returns.'
            );
            return;
          }
        }
      }
      await loadBusiness();
    }
    void init();
    return () => {
      active = false;
    };
  }, [loadBusiness]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSubmitRegistration = async (payload: CreateValetRequestPayload) => {
    setActionError(null);
    setSubmitting(true);

    const signature = JSON.stringify(payload);
    if (!idempotencyRef.current || idempotencyRef.current.signature !== signature) {
      idempotencyRef.current = { signature, key: generateIdempotencyKey() };
    }

    try {
      const created = await customerApi.createRequest(payload, idempotencyRef.current.key);
      idempotencyRef.current = null;
      const newToken = created.customer_token || '';
      if (newToken) {
        writeGuestSession({ token: newToken, businessIdentifier });
        setToken(newToken);
      }
      setTicket(created);
      setScreen('pass');
      realtime.markSynced();
    } catch (err) {
      if (err instanceof GuestApiError && !err.isTransient) {
        idempotencyRef.current = null;
      }
      setActionError(err instanceof Error ? err.message : 'Unable to create valet pass.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestRetrieval = async () => {
    if (!token) return;
    setActionError(null);
    setSubmitting(true);
    try {
      const updated = await customerApi.requestRetrieval(token);
      setTicket(updated);
      realtime.markSynced();
    } catch (err) {
      if (err instanceof GuestApiError && err.status === 409) {
        await refreshTicket(token);
      } else {
        setActionError(err instanceof Error ? err.message : 'Unable to request retrieval right now.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitReview = async (payload: CustomerReviewPayload) => {
    if (!token) return;
    setSubmitting(true);
    try {
      await customerApi.submitReview(token, payload);
      setTicket((prev) => (prev ? { ...prev, review_submitted: true } : prev));
      clearGuestSession();
    } finally {
      setSubmitting(false);
    }
  };

  const handleClearSession = () => {
    clearGuestSession();
    setToken(null);
    setTicket(null);
    setNotifications([]);
    setDraft(EMPTY_DRAFT);
    setActionError(null);
    setScreen('onboarding');
    void loadBusiness();
  };

  return (
    <div className="guest-shell">
      <div className="guest-container">
        <header className="guest-topbar">
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 9 }}>
            <GuestBrandMark size={26} />
            <span style={{ fontSize: 15, fontWeight: 700, letterSpacing: '-0.02em', color: 'var(--viq-guest-text)' }}>
              ValetIQ <span style={{ fontWeight: 500, color: 'var(--viq-guest-muted)' }}>Guest</span>
            </span>
          </div>
          <button
            type="button"
            className="guest-theme-toggle"
            aria-label={`Switch to ${theme === 'charcoal' ? 'Porcelain light' : 'Charcoal dark'} theme`}
            onClick={() => setTheme((prev) => (prev === 'charcoal' ? 'porcelain' : 'charcoal'))}
          >
            {theme === 'charcoal' ? <Sun size={14} aria-hidden="true" /> : <Moon size={14} aria-hidden="true" />}
            <span>{theme === 'charcoal' ? 'Porcelain' : 'Charcoal'}</span>
          </button>
        </header>

        <main>
          {screen === 'onboarding' && (
            <>
              {credentialNotice && (
                <div role="status" className="guest-warn-banner" style={{ marginBottom: 12 }}>
                  {credentialNotice}
                </div>
              )}
              <OnboardingView
                business={business}
                loading={businessLoading}
                error={businessError}
                transientError={businessTransient}
                onRetry={() => void loadBusiness()}
                onStartRequest={() => {
                  setActionError(null);
                  setCredentialNotice(null);
                  setScreen('registration');
                }}
              />
            </>
          )}

          {screen === 'registration' && business && (
            <VehicleRegistrationView
              business={business}
              draft={draft}
              onChangeDraft={setDraft}
              onSubmit={handleSubmitRegistration}
              onBack={() => {
                setActionError(null);
                setScreen('onboarding');
              }}
              submitting={submitting}
              error={actionError}
            />
          )}

          {screen === 'pass' && ticket && token && (
            <DigitalPassView
              token={token}
              ticket={ticket}
              notifications={notifications}
              connectionState={realtime.connectionState}
              freshnessState={realtime.freshnessState}
              lastSyncedAt={realtime.lastSyncedAt}
              notifPermission={notifPermission}
              onEnableNotifications={requestPermission}
              onRefresh={() => refreshTicket(token)}
              onRequestRetrieval={handleRequestRetrieval}
              onSubmitReview={handleSubmitReview}
              onClearSession={handleClearSession}
              submitting={submitting}
              error={actionError}
            />
          )}
        </main>
      </div>
    </div>
  );
}
