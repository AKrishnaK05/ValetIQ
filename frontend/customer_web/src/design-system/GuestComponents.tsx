import React, { useState } from 'react';
import { AlertTriangle, Check, Clock, MapPin, ShieldCheck, Star, WifiOff } from 'lucide-react';

export const GuestVenueHeader: React.FC<{
  businessName: string;
  businessType: string;
  address: string;
  pricingLabel: string;
}> = ({ businessName, businessType, address, pricingLabel }) => (
  <div
    style={{
      background: 'var(--viq-guest-surface)',
      border: '1px solid var(--viq-guest-border)',
      borderRadius: 18,
      padding: 18,
    }}
  >
    <span
      style={{
        fontSize: 11,
        fontWeight: 700,
        letterSpacing: '0.08em',
        textTransform: 'uppercase',
        color: 'var(--viq-guest-accent)',
      }}
    >
      {businessType} · {pricingLabel}
    </span>
    <h1 style={{ margin: '6px 0 4px', fontSize: 22, fontWeight: 800, color: 'var(--viq-guest-text)' }}>
      {businessName}
    </h1>
    <p style={{ margin: 0, fontSize: 13, color: 'var(--viq-guest-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
      <MapPin size={14} aria-hidden="true" />
      <span>{address}</span>
    </p>
  </div>
);

export const GuestActionButton: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' }
> = ({ variant = 'primary', style, children, ...rest }) => (
  <button
    type="button"
    style={{
      width: '100%',
      minHeight: 48,
      padding: '13px 16px',
      borderRadius: 12,
      fontFamily: 'var(--viq-guest-font)',
      fontSize: 15,
      fontWeight: 700,
      cursor: rest.disabled ? 'not-allowed' : 'pointer',
      opacity: rest.disabled ? 0.55 : 1,
      border: variant === 'secondary' ? '1px solid var(--viq-guest-border)' : 'none',
      background:
        variant === 'primary'
          ? 'linear-gradient(135deg, var(--viq-guest-accent), var(--viq-guest-accent-strong))'
          : 'transparent',
      color: variant === 'primary' ? 'var(--viq-guest-on-accent)' : 'var(--viq-guest-text)',
      ...style,
    }}
    {...rest}
  >
    {children}
  </button>
);

export const DigitalValetPass: React.FC<{
  ticketCode: string;
  statusLabel: string;
}> = ({ ticketCode, statusLabel }) => (
  <div
    style={{
      textAlign: 'center',
      padding: 20,
      borderRadius: 18,
      background: 'var(--viq-guest-surface)',
      border: '1px solid var(--viq-guest-accent)',
    }}
  >
    <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.1em', color: 'var(--viq-guest-muted)' }}>
      DIGITAL VALET PASS
    </div>
    <div
      className="viq-tabular"
      style={{
        fontSize: 'clamp(18px, 5vw, 28px)',
        fontWeight: 800,
        letterSpacing: '0.03em',
        overflowWrap: 'anywhere',
        color: 'var(--viq-guest-accent)',
        margin: '6px 0',
      }}
    >
      {ticketCode}
    </div>
    <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--viq-guest-text)' }}>{statusLabel}</div>
  </div>
);

export const GuestVehicleCard: React.FC<{
  registrationNumber: string;
  model: string;
  vehicleType: string;
  color?: string | null;
}> = ({ registrationNumber, model, vehicleType, color }) => (
  <div
    style={{
      background: 'var(--viq-guest-surface)',
      border: '1px solid var(--viq-guest-border)',
      borderRadius: 16,
      padding: 16,
    }}
  >
    <div style={{ fontSize: 11, color: 'var(--viq-guest-muted)', fontWeight: 600 }}>VEHICLE</div>
    <div className="viq-tabular" style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }}>
      {registrationNumber}
    </div>
    <div style={{ fontSize: 13, color: 'var(--viq-guest-muted)', marginTop: 2 }}>
      {model} · {vehicleType}
      {color ? ` · ${color}` : ''}
    </div>
  </div>
);

export const GuestLifecycleProgress: React.FC<{
  steps: { key: string; label: string }[];
  currentIndex: number;
}> = ({ steps, currentIndex }) => (
  <ol style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
    {steps.map((step, idx) => {
      const done = idx < currentIndex;
      const current = idx === currentIndex;
      return (
        <li key={step.key} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            aria-hidden="true"
            style={{
              width: 22,
              height: 22,
              borderRadius: '50%',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 11,
              fontWeight: 700,
              background: done ? 'var(--viq-guest-accent)' : 'var(--viq-guest-surface-2)',
              color: done ? 'var(--viq-guest-on-accent)' : 'var(--viq-guest-text)',
              border: current ? '2px solid var(--viq-guest-accent)' : '1px solid var(--viq-guest-border)',
            }}
          >
            {done ? <Check size={12} /> : idx + 1}
          </span>
          <span style={{ fontSize: 13.5, fontWeight: done || current ? 700 : 400 }}>{step.label}</span>
        </li>
      );
    })}
  </ol>
);

export const GuestEtaRange: React.FC<{ etaSec: number | null }> = ({ etaSec }) => {
  if (etaSec === null || etaSec === undefined) return null;
  const mins = Math.max(1, Math.round(etaSec / 60));
  return (
    <span
      className="viq-tabular"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 6,
        fontSize: 12.5,
        fontWeight: 700,
        color: 'var(--viq-guest-accent)',
      }}
    >
      <Clock size={14} aria-hidden="true" />
      <span>Est. ~{mins} min</span>
    </span>
  );
};

/**
 * Customer-facing pickup instruction without exposing internal facility bay IDs or workforce details.
 */
export const GuestPickupLocation: React.FC<{
  venueName: string;
  pickupInstructions?: string;
}> = ({ venueName, pickupInstructions = 'Main Valet Entrance Desk' }) => (
  <div
    style={{
      background: 'var(--viq-guest-surface)',
      border: '1px solid var(--viq-guest-border)',
      borderRadius: 16,
      padding: 14,
      fontSize: 13,
    }}
  >
    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--viq-guest-accent)' }}>PICKUP POINT</div>
    <div style={{ fontWeight: 600, marginTop: 4 }}>{venueName}</div>
    <div style={{ color: 'var(--viq-guest-muted)', marginTop: 2 }}>{pickupInstructions}</div>
  </div>
);

/**
 * Displays handover OTP to the customer. Physical handover is authorized only upon staff verification.
 */
export const GuestOtpCard: React.FC<{
  otpCode: string;
  attemptsRemaining: number;
  locked: boolean;
  expiresAt?: string | null;
}> = ({ otpCode, attemptsRemaining, locked, expiresAt }) => {
  const isExpired = expiresAt ? new Date(expiresAt).getTime() <= Date.now() : false;
  const expiryLabel = expiresAt
    ? new Date(expiresAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : null;

  return (
    <div
      style={{
        background: 'var(--viq-guest-surface)',
        border: `1px solid ${locked || isExpired ? 'var(--viq-guest-warn-border)' : 'var(--viq-guest-accent)'}`,
        borderRadius: 16,
        padding: 16,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--viq-guest-accent)', fontSize: 12, fontWeight: 700 }}>
          <ShieldCheck size={16} aria-hidden="true" />
          <span>SECURE HANDOVER CODE</span>
        </div>
        {expiryLabel && (
          <span className="viq-tabular" style={{ fontSize: 11.5, color: isExpired ? 'var(--viq-guest-warn-text)' : 'var(--viq-guest-muted)', fontWeight: 600 }}>
            {isExpired ? `Expired at ${expiryLabel}` : `Valid until ${expiryLabel}`}
          </span>
        )}
      </div>
      <div
        className="viq-tabular"
        aria-label={`Handover code ${otpCode.slice(0, 6).split('').join(' ')}`}
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(6, 1fr)',
          gap: 6,
          margin: '12px 0',
        }}
      >
        {otpCode.slice(0, 6).split('').map((digit, i) => (
          <div
            key={i}
            style={{
              padding: '10px 0',
              textAlign: 'center',
              borderRadius: 8,
              border: '1px solid var(--viq-guest-accent)',
              background: 'var(--viq-guest-surface-2)',
              fontSize: 20,
              fontWeight: 800,
              color: 'var(--viq-guest-accent)',
            }}
          >
            {digit}
          </div>
        ))}
      </div>
      <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45, color: 'var(--viq-guest-muted)' }}>
        {locked
          ? 'Verification locked after maximum attempts. Please ask the valet supervisor for Admin PIN override.'
          : isExpired
          ? 'This handover code has expired. Refresh below or ask your valet staff to issue a new code.'
          : `Show this code to your valet staff (${attemptsRemaining} attempts remaining). Physical handover completes only upon staff verification.`}
      </p>
    </div>
  );
};

export interface GuestFeedbackValues {
  overallRating: number;
  waitingTimeRating: number;
  staffBehaviorRating: number;
  vehicleHandlingRating: number;
  communicationRating: number;
  writtenFeedback: string;
}

/**
 * Feedback form preserving written draft text across rating changes.
 */
export const GuestFeedbackForm: React.FC<{
  onSubmit: (values: GuestFeedbackValues) => void;
  submitting?: boolean;
}> = ({ onSubmit, submitting = false }) => {
  const [overallRating, setOverallRating] = useState(5);
  const [waitingTimeRating, setWaitingTimeRating] = useState(5);
  const [staffBehaviorRating, setStaffBehaviorRating] = useState(5);
  const [vehicleHandlingRating, setVehicleHandlingRating] = useState(5);
  const [communicationRating, setCommunicationRating] = useState(5);
  const [writtenFeedback, setWrittenFeedback] = useState('');

  const rows: { label: string; value: number; setter: (n: number) => void }[] = [
    { label: 'Overall Experience', value: overallRating, setter: setOverallRating },
    { label: 'Waiting Time', value: waitingTimeRating, setter: setWaitingTimeRating },
    { label: 'Valet Courtesy', value: staffBehaviorRating, setter: setStaffBehaviorRating },
    { label: 'Vehicle Handling', value: vehicleHandlingRating, setter: setVehicleHandlingRating },
    { label: 'Updates & Clarity', value: communicationRating, setter: setCommunicationRating },
  ];

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit({
          overallRating,
          waitingTimeRating,
          staffBehaviorRating,
          vehicleHandlingRating,
          communicationRating,
          writtenFeedback,
        });
      }}
      style={{
        background: 'var(--viq-guest-surface)',
        border: '1px solid var(--viq-guest-border)',
        borderRadius: 16,
        padding: 16,
        display: 'flex',
        flexDirection: 'column',
        gap: 12,
      }}
    >
      {rows.map((r) => (
        <div key={r.label}>
          <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>{r.label}</div>
          <div style={{ display: 'flex', gap: 6 }}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                aria-label={`${r.label} ${n} stars`}
                aria-pressed={r.value >= n}
                onClick={() => r.setter(n)}
                style={{
                  flex: 1,
                  padding: '8px 0',
                  borderRadius: 8,
                  border: `1px solid ${r.value >= n ? 'var(--viq-guest-accent)' : 'var(--viq-guest-border)'}`,
                  background: 'transparent',
                  color: r.value >= n ? 'var(--viq-guest-accent)' : 'var(--viq-guest-muted)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Star size={16} fill={r.value >= n ? 'currentColor' : 'none'} />
              </button>
            ))}
          </div>
        </div>
      ))}
      <div>
        <label htmlFor="guest-written-feedback" style={{ fontSize: 12.5, fontWeight: 600, display: 'block', marginBottom: 4 }}>
          Written Feedback (Optional)
        </label>
        <textarea
          id="guest-written-feedback"
          rows={3}
          value={writtenFeedback}
          onChange={(e) => setWrittenFeedback(e.target.value)}
          placeholder="Share any comments..."
          style={{
            width: '100%',
            padding: 10,
            borderRadius: 10,
            border: '1px solid var(--viq-guest-border)',
            background: 'var(--viq-guest-bg)',
            color: 'var(--viq-guest-text)',
            fontFamily: 'var(--viq-guest-font)',
            fontSize: 13.5,
          }}
        />
      </div>
      <GuestActionButton type="submit" disabled={submitting}>
        {submitting ? 'Submitting...' : 'Submit Feedback'}
      </GuestActionButton>
    </form>
  );
};

export const GuestConnectivityBanner: React.FC<{
  offline: boolean;
  lastSyncedLabel?: string;
  onRetry?: () => void;
}> = ({ offline, lastSyncedLabel, onRetry }) => {
  if (!offline) return null;
  return (
    <div
      role="status"
      style={{
        background: 'var(--viq-guest-warn-bg)',
        border: '1px solid var(--viq-guest-warn-border)',
        color: 'var(--viq-guest-warn-text)',
        borderRadius: 12,
        padding: 12,
        fontSize: 12.5,
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        gap: 8,
      }}
    >
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
        <WifiOff size={15} aria-hidden="true" />
        <span>Weak signal{lastSyncedLabel ? ` · Last synced ${lastSyncedLabel}` : ''}</span>
      </span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          style={{
            padding: '6px 10px',
            borderRadius: 8,
            border: '1px solid currentColor',
            background: 'transparent',
            color: 'inherit',
            fontWeight: 700,
            fontSize: 12,
            cursor: 'pointer',
          }}
        >
          Retry
        </button>
      )}
    </div>
  );
};

export const GuestExpiredTicketState: React.FC<{ message?: string }> = ({
  message = 'This valet QR code or ticket is inactive or expired. Please contact the venue valet desk.',
}) => (
  <div
    role="alert"
    style={{
      background: 'var(--viq-guest-warn-bg)',
      border: '1px solid var(--viq-guest-warn-border)',
      color: 'var(--viq-guest-warn-text)',
      borderRadius: 16,
      padding: 18,
      textAlign: 'center',
    }}
  >
    <AlertTriangle size={28} aria-hidden="true" style={{ marginBottom: 8 }} />
    <div style={{ fontWeight: 700, fontSize: 15 }}>Ticket or QR Unavailable</div>
    <p style={{ margin: '6px 0 0', fontSize: 13 }}>{message}</p>
  </div>
);

export const GuestCompletedState: React.FC<{ ticketCode: string; onDone?: () => void }> = ({
  ticketCode,
  onDone,
}) => (
  <div
    style={{
      background: 'var(--viq-guest-surface)',
      border: '1px solid var(--viq-guest-border)',
      borderRadius: 16,
      padding: 20,
      textAlign: 'center',
    }}
  >
    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--viq-guest-accent)' }}>HANDOVER COMPLETE</div>
    <h2 style={{ margin: '6px 0 4px', fontSize: 20 }}>Have a safe drive.</h2>
    <p style={{ margin: '0 0 14px', fontSize: 13, color: 'var(--viq-guest-muted)' }}>
      Valet pass {ticketCode} is closed.
    </p>
    {onDone && (
      <GuestActionButton variant="secondary" onClick={onDone}>
        Return to Venue
      </GuestActionButton>
    )}
  </div>
);
