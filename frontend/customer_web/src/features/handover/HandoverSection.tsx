import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { GuestOtpCard } from '../../design-system/GuestComponents';
import { customerApi, GuestApiError } from '../../services/customerApi';
import type { CustomerHandoverCodeResponse, CustomerTicket } from '../../types/guest';

interface HandoverSectionProps {
  token: string;
  ticket: CustomerTicket;
}

export const HandoverSection: React.FC<HandoverSectionProps> = ({ token, ticket }) => {
  const [codeData, setCodeData] = useState<CustomerHandoverCodeResponse | null>(() =>
    ticket.handover_verification.otp_code
      ? {
          otp: ticket.handover_verification.otp_code,
          expires_at: ticket.handover_verification.otp_expires_at || '',
        }
      : null
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchCode = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await customerApi.getHandoverCode(token);
      setCodeData(res);
    } catch (err) {
      setCodeData(null);
      if (err instanceof GuestApiError) {
        setError(err.message);
      } else {
        setError('Handover code is temporarily unavailable. Please check with the valet desk.');
      }
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (ticket.session_status === 'READY_FOR_PICKUP' && !ticket.handover_verification.otp_locked) {
      void fetchCode();
    }
  }, [ticket.session_status, ticket.handover_verification.otp_locked, fetchCode]);

  const expiresAt = codeData?.expires_at || ticket.handover_verification.otp_expires_at;
  const isExpired = Boolean(expiresAt && new Date(expiresAt).getTime() <= Date.now());
  const isLocked = ticket.handover_verification.otp_locked;

  return (
    <section aria-label="Handover verification code" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {loading && !codeData ? (
        <div className="guest-card" aria-busy="true">
          <div className="guest-skeleton" style={{ height: 18, width: '50%' }} />
          <div className="guest-skeleton" style={{ height: 48, width: '100%', marginTop: 12 }} />
        </div>
      ) : isLocked ? (
        <div role="alert" className="guest-warn-banner">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertTriangle size={16} aria-hidden="true" />
            <span>Handover Verification Locked</span>
          </div>
          <p style={{ margin: '6px 0 0', fontWeight: 500 }}>
            Maximum verification attempts reached. Please ask the valet supervisor at the desk for Admin PIN handover override.
          </p>
        </div>
      ) : isExpired ? (
        <div role="status" className="guest-warn-banner">
          <div>Handover Code Expired</div>
          <p style={{ margin: '4px 0 0', fontWeight: 500 }}>
            For your security, expired codes are hidden. Refresh below or ask your valet staff to issue a new code.
          </p>
        </div>
      ) : codeData ? (
        <GuestOtpCard
          otpCode={codeData.otp}
          attemptsRemaining={ticket.handover_verification.otp_attempts_remaining}
          locked={false}
          expiresAt={expiresAt}
        />
      ) : (
        <div role="status" className="guest-card">
          <div style={{ fontWeight: 700, fontSize: 14, color: 'var(--viq-guest-text)' }}>
            Handover Code Unavailable
          </div>
          <p style={{ margin: '6px 0 0', fontSize: 13, color: 'var(--viq-guest-muted)' }}>
            {error || 'Your valet is finalizing your handover code. Please tap refresh or speak with the pickup desk.'}
          </p>
        </div>
      )}

      {!isLocked && (
        <button
          type="button"
          className="guest-inline-action"
          onClick={() => void fetchCode()}
          disabled={loading}
        >
          <RefreshCw size={14} aria-hidden="true" />
          <span>{loading ? 'Refreshing code...' : 'Refresh handover code'}</span>
        </button>
      )}
    </section>
  );
};
