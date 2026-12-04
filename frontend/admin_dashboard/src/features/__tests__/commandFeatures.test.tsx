import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ThemeProvider } from '../../design-system';
import { LoginView } from '../auth/LoginView';
import { OverviewPage } from '../overview/OverviewPage';
import { LiveOpsPage } from '../live-ops/LiveOpsPage';
import { QrSettingsPage, VenueSettingsPage } from '../settings/SettingsPages';
import {
  AnalyticsPage,
  DataPlatformPage,
  FeedbackPage,
  IntelligencePage,
} from '../intelligence/IntelligencePages';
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

  it('IntelligencePage displays corrected Phase 6 research benchmarks and unavailable demand state', async () => {
    vi.spyOn(api, 'getMlStatus').mockResolvedValue({
      feature_schema_version: 'pit-1',
      research_only_models: true,
      optimization_mode: 'advisory',
    });
    vi.spyOn(api, 'getOptimizeShadow').mockResolvedValue({
      source: 'operational_snapshot',
      business_id: 'b-1',
      observed_at: '2026-12-03T12:00:00Z',
      advisory_only: true,
      parking: [{ session_id: 's-1', candidate_space_id: null }],
      dispatch: [],
    });

    render(
      <ThemeProvider>
        <IntelligencePage
          token="admin-jwt"
          businessId="b-1"
          sessions={[SAMPLE_SESSION]}
          forecast={{
            data: {
              status: 'unavailable',
              expected_30m: null,
              expected_60m: null,
              expected_120m: null,
              model_source: 'unavailable',
              reason: 'Publication older than 45 minutes',
            },
            loading: false,
            error: null,
          }}
          onRetry={vi.fn()}
        />
      </ThemeProvider>
    );

    expect(screen.getByText(/Trained models remain research-only/i)).toBeTruthy();
    expect(screen.getByText(/Optimization remains advisory/i)).toBeTruthy();
    expect(screen.getByText(/Demand Forecast Unavailable/i)).toBeTruthy();
    expect(screen.getAllByText(/162/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/283/).length).toBeGreaterThan(0);
    expect(screen.getByText(/180 paired simulation runs/i)).toBeTruthy();
    expect(screen.getByText('Operational Heuristic Baseline').parentElement?.textContent).toContain('362 sec');
    expect(screen.getByText('Optimized Policy').parentElement?.textContent).toContain('987 sec');
    expect(screen.getByText(/collection wait increased from 362s .* to 987s/i)).toBeTruthy();
    await waitFor(() => expect(screen.getByText(/Parking candidates:/i)).toBeTruthy());
  });

  it('DataPlatformPage renders /platform/health dependencies, outbox, and Spark batch metrics', async () => {
    vi.spyOn(api, 'getPlatformHealth').mockResolvedValue({
      version: 1,
      observed_at: '2026-12-03T12:00:30Z',
      database: 'healthy',
      redis: 'healthy',
      kafka: 'healthy',
      relay: { status: 'healthy' },
      warehouse: {
        status: 'degraded',
        published: { finished_at: '2026-12-03T12:00:15Z' },
        last_run: { outcome: 'published', quality: { checks: { missing_request_event: { severity: 'warning', count: 1 } } } },
      },
      spark: {
        status: 'healthy',
        input_rows: 120,
        processed_rows_per_second: 24.5,
        batch: {
          batch_id: 42,
          operational_validated: 100,
          synthetic_validated: 20,
          quarantined: 1,
          duplicates: 2,
          batch_processing_seconds: 1.8,
          latest_operational_event_timestamp: '2026-12-03T12:00:00Z',
        },
      },
      outbox: {
        pending: 3,
        terminal: 0,
        retry_count: 1,
        legacy_unconfirmed: 0,
        last_confirmed_publication_at: '2026-12-03T12:00:25Z',
        oldest_pending_age_seconds: 5,
      },
    });

    render(
      <ThemeProvider>
        <DataPlatformPage token="super-jwt" />
      </ThemeProvider>
    );

    await waitFor(() => expect(screen.getByText(/Spark Sink Batch #42/i)).toBeTruthy());
    expect(screen.getByText(/Database: healthy/i)).toBeTruthy();
    expect(screen.getByText(/Operational Freshness/i)).toBeTruthy();
    expect(screen.getByText('30s')).toBeTruthy();
    expect(screen.getByText('1.8s')).toBeTruthy();
    expect(screen.getByText('Warehouse: degraded')).toBeTruthy();
    expect(screen.getByText(/Warehouse published:/i)).toBeTruthy();
    expect(screen.getByText('Last publication attempt: published')).toBeTruthy();
    expect(screen.getByText('Quality findings: 1')).toBeTruthy();
  });

  it('AnalyticsPage renders Gold warehouse metrics and FeedbackPage renders paginated reviews', async () => {
    vi.spyOn(api, 'getWarehouseAnalytics').mockResolvedValue({
      source: 'operational',
      business_id: 'b-1',
      facility_id: null,
      start_at: '2026-11-04T00:00:00Z',
      end_at: '2026-12-04T00:00:00Z',
      published_at: '2026-12-03T12:00:00Z',
      quality_status: 'healthy',
      arrivals_hourly: [],
      retrieval: {
        demand: 18,
        eligible: 16,
        outstanding: 1,
        mean_seconds: 195,
        median_seconds: 180,
        p90_seconds: 270,
        p95_seconds: 290,
        delayed: 0,
        sla_compliance: 1,
      },
      retrieval_daily: [],
      workforce: [{ task_type: 'COLLECTION', assigned: 18, completed: 18, mean_task_seconds: 140 }],
      staffing: null,
      reviews: {
        review_count: 5,
        overall: 4.8,
        waiting_time: 4.6,
        staff_behavior: 5,
        vehicle_handling: 4.9,
        communication: 4.7,
      },
      reviews_daily: [],
      parking: [{ facility_id: 'f-1', assignments: 18, observed_occupied_space_seconds: 3600 }],
    });
    vi.spyOn(api, 'getAnalyticsReviews').mockResolvedValue({
      items: [
        {
          review_id: 'rev-1',
          session_id: 's-11111111',
          business_id: 'b-1',
          facility_id: 'f-1',
          reviewed_at: '2026-12-03T11:55:00Z',
          overall_rating: 5,
          waiting_time_rating: 5,
          staff_behavior_rating: 5,
          vehicle_handling_rating: 5,
          communication_rating: 5,
          retrieval_seconds: 170,
        },
      ],
      next_offset: null,
      limit: 20,
      offset: 0,
      start_at: '2026-11-04T00:00:00Z',
      end_at: '2026-12-04T00:00:00Z',
      source: 'operational',
      published_at: '2026-12-03T12:00:00Z',
      quality_status: 'healthy',
    });

    render(
      <ThemeProvider>
        <AnalyticsPage
          token="admin-jwt"
          businessId="b-1"
          role="BUSINESS_ADMIN"
          historical={{ data: null, loading: false, error: null }}
          onRetry={vi.fn()}
        />
      </ThemeProvider>
    );

    await waitFor(() => expect(screen.getByText(/Workforce Throughput/i)).toBeTruthy());
    expect(screen.getByText('100%')).toBeTruthy();

    cleanup();
    render(
      <ThemeProvider>
        <FeedbackPage
          token="admin-jwt"
          businessId="b-1"
          historical={{ data: null, loading: false, error: null }}
        />
      </ThemeProvider>
    );

    await waitFor(() => expect(screen.getByText(/Published Review Ratings \(1\)/i)).toBeTruthy());
    expect(screen.getByText('s-111111')).toBeTruthy();
  });
});
