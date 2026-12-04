import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, CommandApiError, notifyCommandLogout } from './api';
import { ThemeProvider } from './design-system';
import { LoginView } from './features/auth/LoginView';
import { FacilitiesPage } from './features/facilities/FacilitiesPage';
import {
  AnalyticsPage,
  DataPlatformPage,
  FeedbackPage,
  IntelligencePage,
} from './features/intelligence/IntelligencePages';
import { LiveOpsPage } from './features/live-ops/LiveOpsPage';
import { OverviewPage } from './features/overview/OverviewPage';
import { SessionDrawer } from './features/sessions/SessionDrawer';
import {
  CancelSessionModal,
  ChangeSlotModal,
  EditSessionModal,
  FetchCarModal,
  PinHandoverModal,
  WalkInModal,
} from './features/sessions/SessionModals';
import { SessionsLedgerPage } from './features/sessions/SessionsLedgerPage';
import { AccountPage, QrSettingsPage, VenueSettingsPage } from './features/settings/SettingsPages';
import { WorkforcePage } from './features/workforce/WorkforcePage';
import { useCommandData } from './hooks/useCommandData';
import { useRealtimeSync } from './hooks/useRealtimeSync';
import { COMMAND_ROUTES, isRouteVisibleForRole, type RouteId } from './routes';
import { CommandShell } from './shell/CommandShell';
import type { AuthUser, SpaceItem, ValetSessionItem } from './types';

const AUTH_STORAGE_KEY = 'valetiq_auth';

function readStoredAuth(): AuthUser | null {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthUser;
    return parsed?.access_token ? parsed : null;
  } catch {
    return null;
  }
}

export function CommandAppContent() {
  const [auth, setAuth] = useState<AuthUser | null>(readStoredAuth);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [activeRoute, setActiveRoute] = useState<RouteId>('overview');
  const [selectedBizId, setSelectedBizId] = useState<string>('');
  const [toast, setToast] = useState<string | null>(null);

  const [inspectedSessionId, setInspectedSessionId] = useState<string | null>(null);
  const [walkInOpen, setWalkInOpen] = useState(false);
  const [fetchCarOpen, setFetchCarOpen] = useState(false);
  const [editSession, setEditSession] = useState<ValetSessionItem | null>(null);
  const [slotSession, setSlotSession] = useState<ValetSessionItem | null>(null);
  const [availableSpaces, setAvailableSpaces] = useState<(SpaceItem & { facility_name: string })[]>([]);
  const [pinSession, setPinSession] = useState<ValetSessionItem | null>(null);
  const [cancelSession, setCancelSession] = useState<ValetSessionItem | null>(null);
  const [mutatingSessionId, setMutatingSessionId] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const handleLogout = useCallback(
    (expired = false) => {
      const currentToken = auth?.access_token;
      notifyCommandLogout();
      localStorage.removeItem(AUTH_STORAGE_KEY);
      setAuth(null);
      setSelectedBizId('');
      setInspectedSessionId(null);
      setSessionExpired(expired);
      if (!expired && currentToken) {
        void api.logout(currentToken).catch(() => {
          // Local credentials already cleared regardless of network ambiguity
        });
      }
    },
    [auth?.access_token]
  );

  useEffect(() => {
    if (!auth?.access_token) return;
    let active = true;
    api.getMe(auth.access_token).catch((err) => {
      if (!active) return;
      if (err instanceof CommandApiError && (err.status === 401 || err.status === 403)) {
        handleLogout(true);
      }
    });
    return () => {
      active = false;
    };
  }, [auth?.access_token]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onExpired = () => handleLogout(true);
    window.addEventListener('valetiq:session-expired', onExpired);
    return () => window.removeEventListener('valetiq:session-expired', onExpired);
  }, [handleLogout]);

  const handleAuthFailure = useCallback(
    (err: unknown) => {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes('401') || msg.toLowerCase().includes('unauthorized') || msg.toLowerCase().includes('expired')) {
        handleLogout(true);
        return true;
      }
      return false;
    },
    [handleLogout]
  );

  // Keep route valid for current user role
  useEffect(() => {
    if (!auth) return;
    const meta = COMMAND_ROUTES.find((r) => r.id === activeRoute);
    if (meta && !isRouteVisibleForRole(meta, auth.role)) {
      setActiveRoute('overview');
    }
  }, [auth, activeRoute]);

  const refreshRef = useRef<() => Promise<void>>(async () => {});

  const realtime = useRealtimeSync({
    token: auth?.access_token || null,
    businessId: selectedBizId,
    onSyncTrigger: () => refreshRef.current(),
    onAuthExpired: () => handleLogout(true),
  });

  const data = useCommandData(
    auth,
    selectedBizId,
    setSelectedBizId,
    realtime.markSynced,
    realtime.markUnavailable
  );
  refreshRef.current = data.refreshAll;

  const handleLogin = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(res));
    setSessionExpired(false);
    setAuth(res);
  };

  const handleSelectBusiness = (nextId: string) => {
    setInspectedSessionId(null);
    setSelectedBizId(nextId);
  };

  const selectedBiz = useMemo(
    () => data.businesses.find((b) => b.business_id === selectedBizId),
    [data.businesses, selectedBizId]
  );

  const inspectedSession = useMemo(
    () => data.sessions.data.find((s) => s.session_id === inspectedSessionId) || null,
    [data.sessions.data, inspectedSessionId]
  );

  const exceptionCount = useMemo(
    () =>
      data.sessions.data.filter(
        (s) => s.session_status === 'RETRIEVAL_REQUESTED' || s.session_status === 'READY_FOR_PICKUP'
      ).length,
    [data.sessions.data]
  );

  const walkInIdemRef = useRef<{ signature: string; key: string } | null>(null);

  const handleCreateWalkIn = async (payload: {
    registration_number: string;
    vehicle_model: string;
    vehicle_type: string;
    vehicle_size: string;
    vehicle_color?: string;
    customer_name?: string;
    customer_phone?: string;
  }) => {
    if (!auth) return;
    const signature = JSON.stringify({ ...payload, business_id: selectedBizId });
    if (!walkInIdemRef.current || walkInIdemRef.current.signature !== signature) {
      walkInIdemRef.current = {
        signature,
        key: typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `viq-${Date.now()}`,
      };
    }
    try {
      await api.createSession(
        auth.access_token,
        {
          ...payload,
          business_id: selectedBizId,
        },
        walkInIdemRef.current.key
      );
      walkInIdemRef.current = null;
      showToast(`Created walk-in ticket for ${payload.registration_number}`);
      void data.refreshAll();
    } catch (err) {
      if (err instanceof CommandApiError && !err.isTransient) {
        walkInIdemRef.current = null;
      }
      throw err;
    }
  };

  const handleRetrieve = async (session: ValetSessionItem) => {
    if (!auth) return;
    setMutatingSessionId(session.session_id);
    try {
      await api.adminRetrieve(auth.access_token, session.session_id, 'Admin requested retrieval');
      showToast(`Retrieval dispatched for ${session.ticket_code}`);
      void data.refreshAll();
    } catch (err) {
      if (!handleAuthFailure(err)) {
        showToast(err instanceof Error ? err.message : 'Unable to start retrieval');
      }
    } finally {
      setMutatingSessionId(null);
    }
  };

  const handleMarkReady = async (session: ValetSessionItem) => {
    if (!auth) return;
    setMutatingSessionId(session.session_id);
    try {
      await api.advanceRetrievalProgress(auth.access_token, session.session_id, 'READY_FOR_PICKUP');
      showToast(`${session.ticket_code} marked Ready for Pickup`);
      void data.refreshAll();
    } catch (err) {
      if (!handleAuthFailure(err)) {
        showToast(err instanceof Error ? err.message : 'Unable to mark vehicle ready');
      }
    } finally {
      setMutatingSessionId(null);
    }
  };

  const handleOpenChangeSlot = async (session: ValetSessionItem) => {
    if (!auth) return;
    setSlotSession(session);
    try {
      const lists = await Promise.all(
        data.facilities.data.map(async (fac) => {
          const spaces = await api.getFacilitySpaces(auth.access_token, fac.facility_id, true);
          return spaces.map((sp) => ({ ...sp, facility_name: fac.facility_name }));
        })
      );
      setAvailableSpaces(lists.flat());
    } catch (err) {
      if (!handleAuthFailure(err)) {
        showToast(err instanceof Error ? err.message : 'Unable to load available spaces');
      }
      setAvailableSpaces([]);
    }
  };

  if (!auth) {
    return <LoginView onLogin={handleLogin} sessionExpired={sessionExpired} />;
  }

  return (
    <>
      <CommandShell
        auth={auth}
        activeRoute={activeRoute}
        onNavigate={setActiveRoute}
        businesses={data.businesses}
        selectedBizId={selectedBizId}
        onSelectBusiness={handleSelectBusiness}
        sessions={data.sessions.data}
        onInspectSession={(s) => setInspectedSessionId(s.session_id)}
        connectionState={realtime.connectionState}
        freshnessState={realtime.freshnessState}
        lastSyncedAt={realtime.lastSyncedAt}
        reconnectAttempt={realtime.reconnectAttempt}
        onRefresh={() => void data.refreshAll()}
        onOpenWalkIn={() => setWalkInOpen(true)}
        onOpenFetchCar={() => setFetchCarOpen(true)}
        onLogout={() => handleLogout(false)}
        exceptionCount={exceptionCount}
        toast={toast}
      >
        {activeRoute === 'overview' && (
          <OverviewPage
            venueName={selectedBiz?.business_name || 'Active Venue'}
            live={data.live}
            historical={data.historical}
            sessions={data.sessions}
            facilities={data.facilities}
            forecast={data.forecast}
            onInspectSession={(s) => setInspectedSessionId(s.session_id)}
            onNavigateLive={() => setActiveRoute('live')}
            onNavigateMap={() => setActiveRoute('facilities')}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'live' && (
          <LiveOpsPage
            sessions={data.sessions}
            onInspect={(s) => setInspectedSessionId(s.session_id)}
            onRetrieve={handleRetrieve}
            onMarkReady={handleMarkReady}
            onWalkIn={() => setWalkInOpen(true)}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'sessions' && (
          <SessionsLedgerPage
            sessions={data.sessions}
            onInspect={(s) => setInspectedSessionId(s.session_id)}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'facilities' && (
          <FacilitiesPage
            token={auth.access_token}
            facilities={data.facilities}
            sessions={data.sessions.data}
            onInspectSession={(s) => setInspectedSessionId(s.session_id)}
            onAddSpaces={async (facilityId, payload) => {
              const res = await api.bulkAddSpaces(auth.access_token, facilityId, payload);
              showToast(`Added ${res.created_count} parking bays`);
              void data.refreshAll();
            }}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'workforce' && (
          <WorkforcePage valets={data.valets} onRetry={() => void data.refreshAll()} />
        )}

        {activeRoute === 'intelligence' && (
          <IntelligencePage
            token={auth.access_token}
            businessId={selectedBizId}
            sessions={data.sessions.data}
            forecast={data.forecast}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'analytics' && (
          <AnalyticsPage
            key={selectedBizId}
            token={auth.access_token}
            businessId={selectedBizId}
            role={auth.role}
            facilities={data.facilities.data}
            historical={data.historical}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'data-platform' && <DataPlatformPage token={auth.access_token} />}

        {activeRoute === 'feedback' && (
          <FeedbackPage
            key={selectedBizId}
            token={auth.access_token}
            businessId={selectedBizId}
            historical={data.historical}
          />
        )}

        {activeRoute === 'qr-settings' && (
          <QrSettingsPage
            qrInfo={data.qrInfo}
            businessName={selectedBiz?.business_name || 'ValetIQ Venue'}
            onRegenerate={async () => {
              if (!selectedBizId) return;
              await api.regenerateBusinessQr(auth.access_token, selectedBizId);
              showToast('Entrance QR token regenerated');
              void data.refreshAll();
            }}
            onToggleStatus={async (nextActive) => {
              if (!selectedBizId) return;
              await api.updateBusinessQrStatus(auth.access_token, selectedBizId, nextActive);
              showToast(nextActive ? 'Entrance QR enabled' : 'Entrance QR paused');
              void data.refreshAll();
            }}
            onRetry={() => void data.refreshAll()}
          />
        )}

        {activeRoute === 'venue-settings' && (
          <VenueSettingsPage
            business={selectedBiz}
            onUpdateAdminPin={async (pin, reason, currentPin) => {
              if (!selectedBizId) return;
              await api.setAdminPin(auth.access_token, selectedBizId, pin, reason, currentPin);
              showToast('Admin override PIN updated');
            }}
          />
        )}

        {activeRoute === 'account' && (
          <AccountPage auth={auth} onLogout={() => handleLogout(false)} />
        )}
      </CommandShell>

      <SessionDrawer
        token={auth.access_token}
        session={inspectedSession}
        open={Boolean(inspectedSession)}
        onOpenChange={(open) => {
          if (!open) setInspectedSessionId(null);
        }}
        onEdit={(s) => setEditSession(s)}
        onChangeSlot={handleOpenChangeSlot}
        onRetrieve={handleRetrieve}
        onMarkReady={handleMarkReady}
        onPinHandover={(s) => setPinSession(s)}
        onCancel={(s) => setCancelSession(s)}
        mutatingSessionId={mutatingSessionId}
      />

      <WalkInModal
        open={walkInOpen}
        onOpenChange={setWalkInOpen}
        onSubmit={handleCreateWalkIn}
      />

      <FetchCarModal
        open={fetchCarOpen}
        onOpenChange={setFetchCarOpen}
        sessions={data.sessions.data}
        onFetch={handleRetrieve}
      />

      <EditSessionModal
        session={editSession}
        onOpenChange={(open) => {
          if (!open) setEditSession(null);
        }}
        onSubmit={async (sessionId, payload) => {
          await api.updateSession(auth.access_token, sessionId, payload);
          showToast('Session details updated');
          void data.refreshAll();
        }}
      />

      <ChangeSlotModal
        session={slotSession}
        spaces={availableSpaces}
        onOpenChange={(open) => {
          if (!open) setSlotSession(null);
        }}
        onSubmit={async (sessionId, spaceId, reason) => {
          await api.overrideSlot(auth.access_token, sessionId, spaceId, reason);
          showToast('Parking bay override applied');
          void data.refreshAll();
        }}
      />

      <PinHandoverModal
        session={pinSession}
        onOpenChange={(open) => {
          if (!open) setPinSession(null);
        }}
        onSubmit={async (sessionId, pin, reason) => {
          await api.adminOverrideHandover(auth.access_token, sessionId, pin, reason);
          showToast('Emergency PIN handover completed');
          void data.refreshAll();
        }}
      />

      <CancelSessionModal
        session={cancelSession}
        onOpenChange={(open) => {
          if (!open) setCancelSession(null);
        }}
        onSubmit={async (sessionId, reason) => {
          await api.cancelSession(auth.access_token, sessionId, reason);
          showToast('Session cancelled');
          void data.refreshAll();
        }}
      />
    </>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <CommandAppContent />
    </ThemeProvider>
  );
}
