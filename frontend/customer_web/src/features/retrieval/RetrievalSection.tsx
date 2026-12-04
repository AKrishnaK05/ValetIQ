import React, { useState } from 'react';
import { Clock } from 'lucide-react';
import {
  GuestActionButton,
  GuestEtaRange,
  GuestLifecycleProgress,
  GuestPickupLocation,
} from '../../design-system/GuestComponents';
import type { CustomerTicket } from '../../types/guest';
import { mapGuestLifecycle, RETRIEVAL_STEPS } from '../../utils/lifecycle';

interface RetrievalSectionProps {
  ticket: CustomerTicket;
  submitting: boolean;
  onRequestRetrieval: () => Promise<void>;
}

export const RetrievalSection: React.FC<RetrievalSectionProps> = ({
  ticket,
  submitting,
  onRequestRetrieval,
}) => {
  const [confirming, setConfirming] = useState(false);
  const [timelineExpanded, setTimelineExpanded] = useState(false);
  const presentation = mapGuestLifecycle(ticket.session_status, Boolean(ticket.retrieval_on_the_way));

  const retrievalElapsedMins = ticket.timestamps.retrieval_request_timestamp
    ? Math.floor(
        Math.max(0, Date.now() - new Date(ticket.timestamps.retrieval_request_timestamp).getTime()) / 60_000
      )
    : 0;
  const isDelayed =
    presentation.phase === 'retrieval' &&
    retrievalElapsedMins >= 10;

  if (presentation.canRequestRetrieval) {
    return (
      <section className="guest-card" aria-label="Vehicle retrieval request">
        <h2 className="guest-section-title" style={{ marginBottom: 4 }}>Ready to Depart?</h2>
        <p className="guest-muted-copy" style={{ marginBottom: 14 }}>
          Request your vehicle a few minutes before heading to the valet entrance.
        </p>

        {!confirming ? (
          <GuestActionButton onClick={() => setConfirming(true)} disabled={submitting}>
            Retrieve My Vehicle
          </GuestActionButton>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <GuestActionButton
              disabled={submitting}
              aria-busy={submitting}
              onClick={async () => {
                await onRequestRetrieval();
                setConfirming(false);
              }}
            >
              {submitting ? 'Dispatching Valet...' : 'Confirm Pickup Request'}
            </GuestActionButton>
            <GuestActionButton
              variant="secondary"
              disabled={submitting}
              onClick={() => setConfirming(false)}
            >
              Keep Vehicle Parked
            </GuestActionButton>
          </div>
        )}
      </section>
    );
  }

  if (presentation.phase === 'ready') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <GuestPickupLocation
          venueName={ticket.business.business_name}
          pickupInstructions="Main Valet Entrance Desk · Staff verification required"
        />
        <button
          type="button"
          className="guest-inline-action"
          aria-expanded={timelineExpanded}
          onClick={() => setTimelineExpanded((v) => !v)}
        >
          {timelineExpanded ? 'Hide retrieval timeline' : 'View retrieval timeline'}
        </button>
        {timelineExpanded && (
          <section className="guest-card" aria-label="Retrieval progress">
            <GuestLifecycleProgress steps={RETRIEVAL_STEPS} currentIndex={presentation.retrievalStepIndex} />
          </section>
        )}
      </div>
    );
  }

  if (presentation.phase !== 'retrieval') {
    return null;
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <section className="guest-card" aria-label="Retrieval progress">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <h2 className="guest-section-title" style={{ margin: 0 }}>Retrieval Progress</h2>
          {ticket.estimated_retrieval_eta_sec != null ? (
            <GuestEtaRange etaSec={ticket.estimated_retrieval_eta_sec} />
          ) : (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--viq-guest-muted)' }}>
              <Clock size={13} aria-hidden="true" />
              ETA updating
            </span>
          )}
        </div>

        {isDelayed && (
          <div role="status" className="guest-warn-banner" style={{ marginBottom: 12 }}>
            Retrieval is taking longer than usual ({retrievalElapsedMins} min). Your request remains active in the valet queue.
          </div>
        )}

        <GuestLifecycleProgress steps={RETRIEVAL_STEPS} currentIndex={presentation.retrievalStepIndex} />
      </section>

      <GuestPickupLocation venueName={ticket.business.business_name} />
    </div>
  );
};
