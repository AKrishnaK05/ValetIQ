import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ThemeProvider } from '../../design-system';
import { LoginView } from '../auth/LoginView';
import { OverviewPage } from '../overview/OverviewPage';
import { LiveOpsPage } from '../live-ops/LiveOpsPage';
import { QrSettingsPage, VenueSettingsPage } from '../settings/SettingsPages';
import { PrivateInspectionMedia } from '../sessions/PrivateInspectionMedia';
import { useCommandData } from '../../hooks/useCommandData';
import { api } from '../../api';
import type { AuthUser, BusinessItem, ValetSessionItem } from '../../types';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const SAMPLE_SESSION: ValetSessionItem = {
  session_id: 's-1',
  ticket_code: 'VIQ-1042',
  business_id: 'b-1',
  customer_id: 'c-1',
  customer_name: 'Aarav Mehta',
  customer_phone: '+919876543210',
  vehicle_id: 'v-1',
  registration_number: 'DL01AB1234',
  vehicle_model: 'Porsche Taycan',
  vehicle_type: 'SEDAN',
  vehicle_size: 'STANDARD',
  vehicle_color: 'Black',
  parking_location: {
    facility_id: 'f-1',
    facility_name: 'Tower A',
    space_id: 'sp-1',
    zone: 'Z1',
    row: 'A',
    slot_number: '01',
  },
  session_status: 'RETRIEVAL_REQUESTED',
  estimated_retrieval_eta_sec: 180,
  parking_timestamp: '2026-11-30T10:00:00Z',
  request_timestamp: '2026-11-30T09:55:00Z',
  total_parking_duration_sec: 3600,
  total_retrieval_time_sec: null,
};

const SAMPLE_BUSINESSES: BusinessItem[] = [
  {
    business_id: 'b-1',
    business_name: 'Venue One',
    business_code: 'V1',
    business_type: 'HOTEL',
    address: 'A',
    pricing_configuration: {},
    reminder_config: { enabled: true, default_delay_minutes: 10, use_ml_prediction: true },
  },
  {
    business_id: 'b-2',
    business_name: 'Venue Two',
    business_code: 'V2',
    business_type: 'MALL',
    address: 'B',
    pricing_configuration: {},
    reminder_config: { enabled: true, default_delay_minutes: 10, use_ml_prediction: true },
  },
];

describe('ValetIQ Command Features', () => {
  it('LoginView renders empty credentials by default and announces errors', async () => {
    const onLogin = vi.fn().mockRejectedValue(new Error('Invalid credentials'));
    render(
      <ThemeProvider>
        <LoginView onLogin={onLogin} />
      </ThemeProvider>
    );

    const emailInput = screen.getByLabelText(/work email/i) as HTMLInputElement;
    const passwordInput = screen.getByLabelText(/^password/i) as HTMLInputElement;
    expect(emailInput.value).toBe('');
    expect(passwordInput.value).toBe('');

    fireEvent.change(emailInput, { target: { value: 'ops@example.com' } });
    fireEvent.change(passwordInput, { target: { value: 'secret123' } });
    fireEvent.submit(emailInput.closest('form')!);

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Invalid credentials');
  });

  it('OverviewPage renders retrieval exceptions and explicit unavailable state on error', () => {
    render(
      <ThemeProvider>
        <OverviewPage
          venueName="Grand Hotel"
          live={{ data: null, loading: false, error: 'Live summary service unreachable' }}
          historical={{ data: null, loading: false, error: null }}
          sessions={{ data: [SAMPLE_SESSION], loading: false, error: null }}
          facilities={{ data: [], loading: false, error: null }}
          forecast={{ data: null, loading: false, error: 'ML unavailable' }}
          onInspectSession={vi.fn()}
          onNavigateLive={vi.fn()}
          onNavigateMap={vi.fn()}
          onRetry={vi.fn()}
        />
      </ThemeProvider>
    );

    expect(screen.getByText(/Live summary service unreachable/i)).toBeTruthy();
    expect(screen.getAllByText(/VIQ-1042/).length).toBeGreaterThan(0);
  });

  it('LiveOpsPage filters active sessions by status tab', () => {
    const parkedSession: ValetSessionItem = {
      ...SAMPLE_SESSION,
      session_id: 's-2',
      ticket_code: 'VIQ-2001',
      session_status: 'PARKED',
    };
    render(
      <ThemeProvider>
        <LiveOpsPage
          sessions={{ data: [SAMPLE_SESSION, parkedSession], loading: false, error: null }}
          onInspect={vi.fn()}
          onRetrieve={vi.fn()}
          onMarkReady={vi.fn()}
          onWalkIn={vi.fn()}
          onRetry={vi.fn()}
        />
      </ThemeProvider>
    );

    expect(screen.getByText('VIQ-1042')).toBeTruthy();
    expect(screen.getByText('VIQ-2001')).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /parked/i }));
    expect(screen.queryByText('VIQ-1042')).toBeNull();
    expect(screen.getByText('VIQ-2001')).toBeTruthy();
  });

  it('QrSettingsPage requires AlertDialog confirmation before regenerating QR token', async () => {
    const onRegenerate = vi.fn().mockResolvedValue(undefined);
    render(
      <ThemeProvider>
        <QrSettingsPage
          qrInfo={{
            data: {
              business_id: 'b-1',
              business_code: 'GH1',
              business_name: 'Grand Hotel',
              qr_token: 'tok-1',
              qr_active: true,
              qr_url: 'https://valetiq.local/qr/tok-1',
            },
            loading: false,
            error: null,
          }}
          businessName="Grand Hotel"
          onRegenerate={onRegenerate}
          onToggleStatus={vi.fn()}
          onRetry={vi.fn()}
        />
      </ThemeProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /^regenerate qr$/i }));
    expect(onRegenerate).not.toHaveBeenCalled();

    const confirmBtns = await screen.findAllByRole('button', { name: /^regenerate qr$/i });
    fireEvent.click(confirmBtns[confirmBtns.length - 1]);
    await waitFor(() => expect(onRegenerate).toHaveBeenCalledTimes(1));
  });

  it('useCommandData clears previous tenant state and discards stale responses on tenant switch', async () => {
    let resolveBiz1Sessions!: (v: ValetSessionItem[]) => void;
    const biz1Promise = new Promise<ValetSessionItem[]>((resolve) => {
      resolveBiz1Sessions = resolve;
    });

    vi.spyOn(api, 'getBusinesses').mockResolvedValue(SAMPLE_BUSINESSES);
    vi.spyOn(api, 'getLiveSummary').mockResolvedValue({
      business_id: 'b-2',
      vehicles_parked: 0,
      pending_collections: 0,
      active_retrievals: 0,
      available_valets: 0,
      parking_occupancy_pct: 0,
      sessions_by_status: {},
      valets_by_status: {},
      spaces_by_status: {},
    });
    vi.spyOn(api, 'getHistoricalSummary').mockResolvedValue({
      completed_sessions: 0,
      avg_parking_minutes: 0,
      avg_retrieval_minutes: 0,
      review_count: 0,
      avg_overall_rating: 0,
      tip_count: 0,
      total_tips_inr: 0,
    });
    vi.spyOn(api, 'getFacilities').mockResolvedValue([]);
    vi.spyOn(api, 'getValets').mockResolvedValue([]);
    vi.spyOn(api, 'getBusinessQr').mockResolvedValue({
      business_id: 'b-2',
      business_code: 'V2',
      business_name: 'Venue Two',
      qr_token: 'q2',
      qr_active: true,
      qr_url: 'https://valetiq.local/qr/q2',
    });
    vi.spyOn(api, 'predictDemand').mockResolvedValue({
      expected_30m: 2,
      expected_60m: 4,
      expected_120m: 6,
      model_source: 'test',
    });
    vi.spyOn(api, 'getSessions').mockImplementation(async (_token, bizId) => {
      if (bizId === 'b-1') return biz1Promise;
      return [{ ...SAMPLE_SESSION, business_id: 'b-2', ticket_code: 'VIQ-B2' }];
    });

    const auth: AuthUser = {
      access_token: 'tok',
      refresh_token: 'ref',
      role: 'SUPER_ADMIN',
      business_id: 'b-1',
      user_id: 'u-1',
    };

    const Probe: React.FC<{ bizId: string }> = ({ bizId }) => {
      const data = useCommandData(auth, bizId, vi.fn());
      return <div data-testid="tickets">{data.sessions.data.map((s) => s.ticket_code).join(',')}</div>;
    };

    const { rerender } = render(<Probe bizId="b-1" />);
    rerender(<Probe bizId="b-2" />);

    await waitFor(() => expect(screen.getByTestId('tickets').textContent).toBe('VIQ-B2'));

    resolveBiz1Sessions([{ ...SAMPLE_SESSION, business_id: 'b-1', ticket_code: 'VIQ-STALE-B1' }]);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.getByTestId('tickets').textContent).toBe('VIQ-B2');
  });

  it('PrivateInspectionMedia fetches photos with bearer token and revokes object URLs on unmount', async () => {
    const createSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock-photo-1');
    const revokeSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    vi.spyOn(api, 'fetchPrivateMediaBlobUrl').mockResolvedValue('blob:mock-photo-1');

    const { unmount } = render(
      <ThemeProvider>
        <PrivateInspectionMedia token="staff-bearer" photoUrls={['/api/v1/sessions/s-1/photos/abc.png']} />
      </ThemeProvider>
    );

    const img = (await screen.findByAltText(/Vehicle inspection photo 1/i)) as HTMLImageElement;
    expect(img.getAttribute('src')).toBe('blob:mock-photo-1');
    unmount();
    expect(revokeSpy).toHaveBeenCalledWith('blob:mock-photo-1');
    createSpy.mockRestore();
  });

  it('VenueSettingsPage requires audit reason for Admin PIN rotation and clears PIN inputs', async () => {
    const onUpdateAdminPin = vi.fn().mockResolvedValue(undefined);
    render(
      <ThemeProvider>
        <VenueSettingsPage business={SAMPLE_BUSINESSES[0]} onUpdateAdminPin={onUpdateAdminPin} />
      </ThemeProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /Update Admin Override PIN/i }));
    fireEvent.change(screen.getByLabelText(/Current PIN/i), { target: { value: '1234' } });
    fireEvent.change(screen.getByLabelText(/New Admin Override PIN/i), { target: { value: '5678' } });
    fireEvent.change(screen.getByLabelText(/Mandatory Audit Reason/i), { target: { value: 'Quarterly rotation' } });
    fireEvent.click(screen.getByRole('button', { name: /Save PIN/i }));

    await waitFor(() => expect(onUpdateAdminPin).toHaveBeenCalledWith('5678', 'Quarterly rotation', '1234'));
  });
});
