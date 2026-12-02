import React, { useState } from 'react';
import { Bell, CheckCircle2, ChevronDown, ChevronUp, RefreshCw } from 'lucide-react';
import {
  DigitalValetPass,
  GuestActionButton,
  GuestCompletedState,
  GuestConnectivityBanner,
  GuestExpiredTicketState,
  GuestFeedbackForm,
  GuestLifecycleProgress,
  GuestVehicleCard,
  type GuestFeedbackValues,
} from '../../design-system/GuestComponents';
import type { GuestConnectionState, GuestFreshnessState } from '../../hooks/useGuestRealtime';
import type { NotificationPermissionState } from '../../hooks/useGuestNotifications';
import type { CustomerNotificationItem, CustomerReviewPayload, CustomerTicket } from '../../types/guest';
import { mapGuestLifecycle, PARKING_STEPS } from '../../utils/lifecycle';
import { HandoverSection } from '../handover/HandoverSection';
import { RetrievalSection } from '../retrieval/RetrievalSection';

interface DigitalPassViewProps {
  token: string;
  ticket: CustomerTicket;
  notifications: CustomerNotificationItem[];
  connectionState: GuestConnectionState;
  freshnessState: GuestFreshnessState;
  lastSyncedAt: Date | null;
  notifPermission: NotificationPermissionState;
  onEnableNotifications: () => Promise<void>;
  onRefresh: () => Promise<void>;
  onRequestRetrieval: () => Promise<void>;
  onSubmitReview: (payload: CustomerReviewPayload) => Promise<void>;
  onClearSession: () => void;
  submitting: boolean;
  error: string | null;
}

function formatSyncTime(date: Date | null): string | undefined {
  if (!date) return undefined;
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export const DigitalPassView: React.FC<DigitalPassViewProps> = ({
  token,
  ticket,
  notifications,
  connectionState,
  freshnessState,
  lastSyncedAt,
  notifPermission,
  onEnableNotifications,
  onRefresh,
  onRequestRetrieval,
  onSubmitReview,
  onClearSession,
  submitting,
  error,
}) => {
  const [feedbackSkipped, setFeedbackSkipped] = useState(false);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);
  const [custodyExpanded, setCustodyExpanded] = useState(false);
  const presentation = mapGuestLifecycle(ticket.session_status, Boolean(ticket.retrieval_on_the_way));

  const showOfflineBanner = freshnessState !== 'fresh';
  const showNonDuplicateError = Boolean(error && !showOfflineBanner);

  const checkInTime = new Date(ticket.timestamps.request_timestamp).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  // Contextual notification prompt: only while waiting for parking or retrieval (not when already READY or terminal)
  const showNotificationPrompt =
    notifPermission === 'default' &&
    (presentation.phase === 'collection' || presentation.phase === 'parked' || presentation.phase === 'retrieval');

  const handleFeedback = async (values: GuestFeedbackValues) => {
    setFeedbackError(null);
    try {
      await onSubmitReview({
        overall_rating: values.overallRating,
        waiting_time_rating: values.waitingTimeRating,
        staff_behavior_rating: values.staffBehaviorRating,
        vehicle_handling_rating: values.vehicleHandlingRating,
        communication_rating: values.communicationRating,
        written_feedback: values.writtenFeedback.trim() || undefined,
      });
    } catch (err) {
      setFeedbackError(err instanceof Error ? err.message : 'Unable to submit feedback right now.');
    }
  };

  if (presentation.phase === 'cancelled') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <GuestExpiredTicketState message={presentation.description} />
        <GuestActionButton variant="secondary" onClick={onClearSession}>
          Return to Venue
        </GuestActionButton>
      </div>
    );
  }

  // Completed phase: single concise completion experience without redundant status/pass cards
  if (presentation.phase === 'completed') {
    if (ticket.review_submitted || feedbackSkipped) {
      return <GuestCompletedState ticketCode={ticket.ticket_code} onDone={onClearSession} />;
    }
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <section className="guest-card" aria-live="polite">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <CheckCircle2 size={22} style={{ color: 'var(--viq-guest-ok)', flexShrink: 0 }} aria-hidden="true" />
            <div>
              <h1 className="guest-page-title" style={{ margin: 0, fontSize: 19 }}>
                Handover Complete · {ticket.ticket_code}
              </h1>
              <p className="guest-muted-copy" style={{ marginTop: 2 }}>
                {ticket.business.business_name}. Share optional feedback before closing.
              </p>
            </div>
          </div>
        </section>

        {feedbackError && (
          <div role="alert" className="guest-alert-banner">
            {feedbackError}
          </div>
        )}

        <GuestFeedbackForm onSubmit={handleFeedback} submitting={submitting} />

        <button
          type="button"
          className="guest-inline-action"
          onClick={() => setFeedbackSkipped(true)}
        >
          Skip feedback and finish
        </button>
      </div>
    );
  }

  const syncLabel =
    connectionState === 'connected'
      ? 'Live'
      : lastSyncedAt
      ? `Synced ${formatSyncTime(lastSyncedAt)}`
      : 'Syncing';

  const statusHeader = (
    <section className="guest-card" aria-live="polite" style={{ padding: '14px 16px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
        <div>
          <h1 className="guest-page-title" style={{ margin: 0, fontSize: 18 }}>{presentation.headline}</h1>
          <p className="guest-muted-copy" style={{ marginTop: 3, fontSize: 13 }}>{presentation.description}</p>
        </div>
        <button
          type="button"
          className="guest-icon-btn"
          aria-label="Refresh ticket status"
          onClick={() => void onRefresh()}
        >
          <RefreshCw size={15} />
        </button>
      </div>
      <div className="guest-meta-row">
        <span>{ticket.business.business_name}</span>
        <span>Check-in {checkInTime}</span>
        <span>{syncLabel}</span>
      </div>
    </section>
  );

  const vehicleBlock = (
    <GuestVehicleCard
      registrationNumber={ticket.vehicle.registration_number}
      model={ticket.vehicle.vehicle_model}
      vehicleType={ticket.vehicle.vehicle_type}
      color={ticket.vehicle.vehicle_color}
    />
  );

  const notificationBlock = showNotificationPrompt ? (
    <button
      type="button"
      className="guest-inline-action"
      onClick={() => void onEnableNotifications()}
    >
      <Bell size={14} aria-hidden="true" />
      <span>Notify me when vehicle is parked or ready</span>
    </button>
  ) : null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <GuestConnectivityBanner
        offline={showOfflineBanner}
        lastSyncedLabel={formatSyncTime(lastSyncedAt)}
        onRetry={() => void onRefresh()}
      />

      {showNonDuplicateError && (
        <div role="alert" className="guest-alert-banner">
          {error}
        </div>
      )}

      <DigitalValetPass ticketCode={ticket.ticket_code} statusLabel={presentation.badgeLabel} />

      {/* State-dependent priority ordering */}
      {presentation.phase === 'ready' && (
        <>
          {presentation.showHandoverCode && <HandoverSection token={token} ticket={ticket} />}
          <RetrievalSection
            ticket={ticket}
            submitting={submitting}
            onRequestRetrieval={onRequestRetrieval}
          />
          {statusHeader}
          {vehicleBlock}
        </>
      )}

      {presentation.phase === 'parked' && (
        <>
          <RetrievalSection
            ticket={ticket}
            submitting={submitting}
            onRequestRetrieval={onRequestRetrieval}
          />
          {statusHeader}
          {vehicleBlock}
          {notificationBlock}
          <button
            type="button"
            className="guest-inline-action"
            aria-expanded={custodyExpanded}
            onClick={() => setCustodyExpanded((v) => !v)}
          >
            {custodyExpanded ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}
            <span>{custodyExpanded ? 'Hide custody timeline' : 'View check-in & custody timeline'}</span>
          </button>
          {custodyExpanded && (
            <section className="guest-card" aria-label="Collection and parking progress">
              <GuestLifecycleProgress steps={PARKING_STEPS} currentIndex={presentation.parkingStepIndex} />
            </section>
          )}
        </>
      )}

      {presentation.phase === 'retrieval' && (
        <>
          {statusHeader}
          <RetrievalSection
            ticket={ticket}
            submitting={submitting}
            onRequestRetrieval={onRequestRetrieval}
          />
          {vehicleBlock}
          {notificationBlock}
        </>
      )}

      {(presentation.phase === 'collection' || presentation.phase === 'unknown') && (
        <>
          {statusHeader}
          {vehicleBlock}
          {notificationBlock}
          <section className="guest-card" aria-label="Collection and parking progress">
            <h2 className="guest-section-title" style={{ marginBottom: 12 }}>Valet Custody Timeline</h2>
            <GuestLifecycleProgress steps={PARKING_STEPS} currentIndex={presentation.parkingStepIndex} />
          </section>
        </>
      )}

      {notifications.length > 0 && (
        <section className="guest-card" aria-label="Recent status updates">
          <h2 className="guest-section-title" style={{ marginBottom: 8 }}>Recent Updates</h2>
          <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 6 }}>
            {notifications.slice(0, 3).map((n) => (
              <li key={n.notification_id} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, color: 'var(--viq-guest-muted)' }}>
                <span>{n.template.replace(/_/g, ' ')}</span>
                <span className="viq-tabular">
                  {new Date(n.sent_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
};
