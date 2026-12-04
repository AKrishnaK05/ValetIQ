import React from 'react';
import { Car, Clock, ShieldCheck } from 'lucide-react';
import {
  GuestActionButton,
  GuestExpiredTicketState,
  GuestVenueHeader,
} from '../../design-system/GuestComponents';
import type { CustomerBusinessInfo } from '../../types/guest';

interface OnboardingViewProps {
  business: CustomerBusinessInfo | null;
  loading: boolean;
  error: string | null;
  transientError?: boolean;
  onRetry: () => void;
  onStartRequest: () => void;
}

function formatPricing(biz: CustomerBusinessInfo): string {
  const cfg = biz.pricing_configuration;
  if (!cfg || !cfg.mode) return 'Valet Concierge';
  if (cfg.mode === 'COMPLIMENTARY' || cfg.flat_fee === 0) return 'Complimentary Valet';
  if (cfg.flat_fee) return `${cfg.currency || '₹'}${cfg.flat_fee} Flat Valet`;
  return 'Valet Service';
}

export const OnboardingView: React.FC<OnboardingViewProps> = ({
  business,
  loading,
  error,
  transientError = false,
  onRetry,
  onStartRequest,
}) => {
  if (loading) {
    return (
      <div className="guest-card" aria-busy="true">
        <div className="guest-skeleton" style={{ height: 22, width: '55%' }} />
        <div className="guest-skeleton" style={{ height: 14, width: '80%', marginTop: 10 }} />
        <div className="guest-skeleton" style={{ height: 48, width: '100%', marginTop: 20 }} />
      </div>
    );
  }

  if (error || !business) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <GuestExpiredTicketState
          message={error || 'This entrance QR code is invalid or no longer active.'}
        />
        {transientError && (
          <GuestActionButton variant="secondary" onClick={onRetry}>
            Retry Connection
          </GuestActionButton>
        )}
      </div>
    );
  }

  if (business.qr_active === false) {
    return (
      <GuestExpiredTicketState message="Valet QR onboarding is currently paused at this venue. Please speak with the valet desk." />
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <GuestVenueHeader
        businessName={business.business_name}
        businessType={business.business_type}
        address={business.address}
        pricingLabel={formatPricing(business)}
      />

      <section className="guest-card" aria-labelledby="how-it-works-heading">
        <h2 id="how-it-works-heading" className="guest-section-title">
          Digital Valet Concierge
        </h2>
        <p className="guest-muted-copy">
          No app download or account registration required. Your digital pass stays active in this browser session.
        </p>

        <ol className="guest-steps-list">
          <li>
            <Car size={16} aria-hidden="true" className="guest-accent-icon" />
            <span>Enter your vehicle plate and model to receive an instant digital valet pass.</span>
          </li>
          <li>
            <Clock size={16} aria-hidden="true" className="guest-accent-icon" />
            <span>Track live collection, safe parking, and request retrieval when ready to leave.</span>
          </li>
          <li>
            <ShieldCheck size={16} aria-hidden="true" className="guest-accent-icon" />
            <span>Present your 6-digit handover code to the valet at pickup for verified release.</span>
          </li>
        </ol>
      </section>

      <GuestActionButton onClick={onStartRequest}>
        Request Valet Parking
      </GuestActionButton>
    </div>
  );
};
