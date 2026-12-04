import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { mapGuestLifecycle } from '../utils/lifecycle';
import { OnboardingView } from '../features/onboarding/OnboardingView';
import { VehicleRegistrationView } from '../features/vehicle-registration/VehicleRegistrationView';
import { HandoverSection } from '../features/handover/HandoverSection';
import { DigitalPassView } from '../features/digital-pass/DigitalPassView';
import { customerApi, GuestApiError } from '../services/customerApi';
import type { CustomerBusinessInfo, CustomerTicket } from '../types/guest';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const SAMPLE_BIZ: CustomerBusinessInfo = {
  business_id: 'venue-a',
  business_code: 'DEMO-A',
  business_name: 'Oberoi Grand Concierge',
  business_type: 'HOTEL',
  address: '15 Jawaharlal Nehru Rd',
  pricing_configuration: { mode: 'COMPLIMENTARY', flat_fee: 0 },
  qr_active: true,
};

const SAMPLE_TICKET: CustomerTicket = {
  ticket_code: 'VIQ-9021',
  session_status: 'READY_FOR_PICKUP',
  retrieval_on_the_way: false,
  business: {
    business_name: 'Oberoi Grand Concierge',
    business_type: 'HOTEL',
    address: '15 Jawaharlal Nehru Rd',
  },
  vehicle: {
    registration_number: 'DL01AB1234',
    vehicle_model: 'Porsche Taycan',
    vehicle_type: 'SEDAN',
    vehicle_color: 'Black',
    vehicle_size: 'STANDARD',
  },
  estimated_retrieval_eta_sec: null,
  timestamps: {
    request_timestamp: '2026-12-01T10:00:00Z',
    collection_timestamp: '2026-12-01T10:02:00Z',
    parking_timestamp: '2026-12-01T10:05:00Z',
    retrieval_request_timestamp: '2026-12-01T11:00:00Z',
    retrieval_start_timestamp: '2026-12-01T11:01:00Z',
    vehicle_ready_timestamp: '2026-12-01T11:04:00Z',
    handover_timestamp: null,
  },
  handover_verification: {
    otp_required: true,
    otp_expires_at: new Date(Date.now() + 300_000).toISOString(),
    otp_attempts_remaining: 5,
    otp_locked: false,
  },
  review_submitted: false,
};

describe('ValetIQ Guest Concierge Features', () => {
  it('maps all backend lifecycle states and unknown fallback safely', () => {
    expect(mapGuestLifecycle('REQUESTED').parkingStepIndex).toBe(0);
    expect(mapGuestLifecycle('COLLECTION_ASSIGNED').badgeLabel).toBe('Valet Assigned');
    expect(mapGuestLifecycle('RECEIVED').parkingStepIndex).toBe(2);
    expect(mapGuestLifecycle('PARKING_ASSIGNED').parkingStepIndex).toBe(3);
    expect(mapGuestLifecycle('PARKED').canRequestRetrieval).toBe(true);
    expect(mapGuestLifecycle('RETRIEVAL_REQUESTED').retrievalStepIndex).toBe(0);
    expect(mapGuestLifecycle('RETRIEVAL_ASSIGNED').retrievalStepIndex).toBe(1);
    expect(mapGuestLifecycle('RETRIEVING', false).retrievalStepIndex).toBe(2);
    expect(mapGuestLifecycle('RETRIEVING', true).retrievalStepIndex).toBe(3);
    expect(mapGuestLifecycle('READY_FOR_PICKUP').showHandoverCode).toBe(true);
    expect(mapGuestLifecycle('COMPLETED').isTerminal).toBe(true);
    expect(mapGuestLifecycle('CANCELLED').phase).toBe('cancelled');
    expect(mapGuestLifecycle('UNEXPECTED_STATE').phase).toBe('unknown');
  });

  it('OnboardingView handles active QR, paused QR, and transient error retry', () => {
    const onStart = vi.fn();
    const { rerender } = render(
      <OnboardingView
        business={SAMPLE_BIZ}
        loading={false}
        error={null}
        onRetry={vi.fn()}
        onStartRequest={onStart}
      />
    );
    expect(screen.getByText('Oberoi Grand Concierge')).toBeInTheDocument();
    expect(screen.queryByText('venue-a')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Request Valet Parking/i }));
    expect(onStart).toHaveBeenCalledTimes(1);

    rerender(
      <OnboardingView
        business={{ ...SAMPLE_BIZ, qr_active: false }}
        loading={false}
        error={null}
        onRetry={vi.fn()}
        onStartRequest={onStart}
      />
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/paused/i);

    const onRetry = vi.fn();
    rerender(
      <OnboardingView
        business={null}
        loading={false}
        error="Temporary network error"
        transientError
        onRetry={onRetry}
        onStartRequest={onStart}
      />
    );
    fireEvent.click(screen.getByRole('button', { name: /Retry Connection/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('VehicleRegistrationView preserves form draft on validation error and disables duplicate submit', async () => {
    let resolveSubmit!: () => void;
    const onSubmit = vi.fn(
      () => new Promise<void>((resolve) => { resolveSubmit = resolve; })
    );
    let draft = {
      registrationNumber: 'DL01',
      vehicleType: 'SEDAN',
      vehicleModel: '',
      vehicleColor: 'Black',
      customerName: 'Aarav',
      customerPhone: '',
    };
    const { rerender } = render(
      <VehicleRegistrationView
        business={SAMPLE_BIZ}
        draft={draft}
        onChangeDraft={(next) => { draft = next; }}
        onSubmit={onSubmit}
        onBack={vi.fn()}
        submitting={false}
        error={null}
      />
    );

    // Missing model triggers accessible validation alert without clearing draft
    fireEvent.click(screen.getByRole('button', { name: /Confirm & Request Valet/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/vehicle make and model/i);
    expect((screen.getByLabelText(/Registration/i) as HTMLInputElement).value).toBe('DL01');

    // Fill model and submit -> disabled while submitting
    draft = { ...draft, vehicleModel: 'Porsche Taycan' };
    rerender(
      <VehicleRegistrationView
        business={SAMPLE_BIZ}
        draft={draft}
        onChangeDraft={(next) => { draft = next; }}
        onSubmit={onSubmit}
        onBack={vi.fn()}
        submitting={true}
        error={null}
      />
    );
    expect(screen.getByRole('button', { name: /Issuing Digital Pass/i })).toBeDisabled();
    resolveSubmit?.();
  });

  it('HandoverSection fetches handover-code with bearer and renders no client-side OTP verification control', async () => {
    vi.spyOn(customerApi, 'getHandoverCode').mockResolvedValue({
      otp: '482915',
      expires_at: new Date(Date.now() + 300_000).toISOString(),
    });

    render(<HandoverSection token="guest-bearer-1" ticket={SAMPLE_TICKET} />);
    await waitFor(() => expect(screen.getByLabelText(/Handover code 4 8 2 9 1 5/i)).toBeInTheDocument());
    expect(screen.queryByRole('button', { name: /verify otp/i })).toBeNull();
  });

  it('HandoverSection shows calm recovery message when handover code is temporarily unavailable', async () => {
    vi.spyOn(customerApi, 'getHandoverCode').mockRejectedValue(
      new GuestApiError('Code temporarily unavailable', 503)
    );
    render(<HandoverSection token="guest-bearer-1" ticket={SAMPLE_TICKET} />);
    expect(await screen.findByText(/Handover Code Unavailable/i)).toBeInTheDocument();
  });

  it('HandoverSection hides expired OTP digits and displays expiry guidance', async () => {
    vi.spyOn(customerApi, 'getHandoverCode').mockResolvedValue({
      otp: '999888',
      expires_at: new Date(Date.now() - 60_000).toISOString(),
    });
    render(<HandoverSection token="guest-bearer-1" ticket={SAMPLE_TICKET} />);
    expect(await screen.findByText(/Handover Code Expired/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Handover code 9 9 9 8 8 8/i)).toBeNull();
  });

  it('DigitalPassView prioritizes Retrieve action when PARKED and OTP when READY_FOR_PICKUP with contextual notifications', async () => {
    vi.spyOn(customerApi, 'getHandoverCode').mockResolvedValue({
      otp: '482915',
      expires_at: new Date(Date.now() + 300_000).toISOString(),
    });

    const parkedTicket = { ...SAMPLE_TICKET, session_status: 'PARKED' };
    const { rerender } = render(
      <DigitalPassView
        token="guest-bearer-1"
        ticket={parkedTicket}
        notifications={[]}
        connectionState="connected"
        freshnessState="fresh"
        lastSyncedAt={new Date()}
        notifPermission="default"
        onEnableNotifications={vi.fn()}
        onRefresh={vi.fn()}
        onRequestRetrieval={vi.fn()}
        onSubmitReview={vi.fn()}
        onClearSession={vi.fn()}
        submitting={false}
        error={null}
      />
    );

    const retrieveBtn = screen.getByRole('button', { name: /Retrieve My Vehicle/i });
    const timelineToggle = screen.getByRole('button', { name: /View check-in & custody timeline/i });
    expect(
      Boolean(retrieveBtn.compareDocumentPosition(timelineToggle) & Node.DOCUMENT_POSITION_FOLLOWING)
    ).toBe(true);
    expect(screen.getByRole('button', { name: /Notify me when vehicle is parked or ready/i })).toBeInTheDocument();

    rerender(
      <DigitalPassView
        token="guest-bearer-1"
        ticket={SAMPLE_TICKET}
        notifications={[]}
        connectionState="connected"
        freshnessState="fresh"
        lastSyncedAt={new Date()}
        notifPermission="default"
        onEnableNotifications={vi.fn()}
        onRefresh={vi.fn()}
        onRequestRetrieval={vi.fn()}
        onSubmitReview={vi.fn()}
        onClearSession={vi.fn()}
        submitting={false}
        error={null}
      />
    );

    const otpCard = await screen.findByLabelText(/Handover code 4 8 2 9 1 5/i);
    const vehicleLabel = screen.getByText('VEHICLE');
    expect(Boolean(otpCard.compareDocumentPosition(vehicleLabel) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
    expect(screen.queryByRole('button', { name: /Notify me when vehicle is parked or ready/i })).toBeNull();
  });

  it('DigitalPassView renders single concise completion + 5-dimension feedback when COMPLETED', () => {
    const completedTicket = { ...SAMPLE_TICKET, session_status: 'COMPLETED', review_submitted: false };
    render(
      <DigitalPassView
        token="guest-bearer-1"
        ticket={completedTicket}
        notifications={[]}
        connectionState="connected"
        freshnessState="fresh"
        lastSyncedAt={new Date()}
        notifPermission="default"
        onEnableNotifications={vi.fn()}
        onRefresh={vi.fn()}
        onRequestRetrieval={vi.fn()}
        onSubmitReview={vi.fn()}
        onClearSession={vi.fn()}
        submitting={false}
        error={null}
      />
    );

    expect(screen.getByRole('heading', { name: /Handover Complete · VIQ-9021/i })).toBeInTheDocument();
    expect(screen.queryByText(/DIGITAL VALET PASS/i)).toBeNull();
    expect(screen.getByRole('button', { name: /Submit Feedback/i })).toBeInTheDocument();
  });
});
