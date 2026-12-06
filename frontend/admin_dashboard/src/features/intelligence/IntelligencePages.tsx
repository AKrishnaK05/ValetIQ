import React, { useCallback, useEffect, useState } from 'react';
import { api, CommandApiError } from '../../api';
import {
  Badge,
  BarComparisonChart,
  Button,
  CumulativeForecastChart,
  EmptyState,
  ErrorState,
  KpiBand,
  PageHeader,
  Skeleton,
  Surface,
} from '../../design-system';
import type { DemandForecast, PanelState } from '../../hooks/useCommandData';
import type {
  AnalyticsReviewsResponse,
  AuthUser,
  FacilityOccupancy,
  HistoricalSummary,
  MlStatusResponse,
  OptimizeShadowResponse,
  PlatformDependencyState,
  PlatformHealthResponse,
  RetrievalEtaResponse,
  ValetSessionItem,
  WarehouseAnalyticsResponse,
} from '../../types';

function formatUtc(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
}

function formatNum(v: number | null | undefined, suffix = '', decimalPlaces?: number): string {
  if (v == null || Number.isNaN(v)) return '—';
  return `${decimalPlaces === undefined ? v : v.toFixed(decimalPlaces)}${suffix}`;
}

function defaultDateWindow(): { start: string; end: string } {
  const now = new Date();
  const end = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
  const start = new Date(end.getTime() - 30 * 86400_000);
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  };
}

function dependencyTone(state?: PlatformDependencyState | string | null): 'ok' | 'warn' | 'danger' | 'neutral' {
  switch (state) {
    case 'healthy':
      return 'ok';
    case 'starting':
    case 'degraded':
      return 'warn';
    case 'unavailable':
      return 'danger';
    default:
      return 'neutral';
  }
}

export const IntelligencePage: React.FC<{
  token?: string;
  businessId?: string;
  sessions?: ValetSessionItem[];
  forecast: PanelState<DemandForecast | null>;
  onRetry: () => void;
}> = ({ token, businessId, sessions = [], forecast, onRetry }) => {
  const [mlStatus, setMlStatus] = useState<MlStatusResponse | null>(null);
  const [shadow, setShadow] = useState<OptimizeShadowResponse | null>(null);
  const [shadowError, setShadowError] = useState<string | null>(null);
  const [etaSessionId, setEtaSessionId] = useState<string>('');
  const [walkSec, setWalkSec] = useState<string>('120');
  const [driveSec, setDriveSec] = useState<string>('90');
  const [etaResult, setEtaResult] = useState<RetrievalEtaResponse | null>(null);
  const [etaError, setEtaError] = useState<string | null>(null);
  const [etaLoading, setEtaLoading] = useState(false);

  const retrievalSessions = sessions.filter((s) =>
    ['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING'].includes(s.session_status)
  );

  useEffect(() => {
    if (!token || !businessId) return;
    let active = true;
    setShadow(null);
    setShadowError(null);

    void Promise.allSettled([
      api.getMlStatus(token),
      api.getOptimizeShadow(token, businessId),
    ]).then(([rStatus, rShadow]) => {
      if (!active) return;
      if (rStatus.status === 'fulfilled') setMlStatus(rStatus.value);
      if (rShadow.status === 'fulfilled') {
        setShadow(rShadow.value);
      } else {
        setShadowError(rShadow.reason?.message || 'Shadow optimization snapshot unavailable');
      }
    });

    return () => {
      active = false;
    };
  }, [token, businessId]);

  const handleComputeEta = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setEtaLoading(true);
    setEtaError(null);
    try {
      const payload = etaSessionId
        ? { session_id: etaSessionId }
        : {
            walking_time_sec: Math.max(0, Number(walkSec) || 0),
            driving_time_sec: Math.max(0, Number(driveSec) || 0),
          };
      const res = await api.predictRetrievalTime(token, payload);
      setEtaResult(res);
    } catch (err) {
      setEtaError(err instanceof Error ? err.message : 'Unable to compute retrieval ETA');
      setEtaResult(null);
    } finally {
      setEtaLoading(false);
    }
  };

  const fc = forecast.data;
  const forecastAvailable =
    fc != null &&
    fc.status !== 'unavailable' &&
    fc.expected_30m != null &&
    fc.expected_60m != null &&
    fc.expected_120m != null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader
        title="Intelligence & Advisory Optimization"
        subtitle="Advisory travel/demand estimates paired with corrected offline research evaluation"
        actions={
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <Badge tone="warn">Trained models remain research-only</Badge>
            <Badge tone="neutral">Optimization remains advisory</Badge>
          </div>
        }
      />

      {fc && !forecastAvailable && !forecast.loading && (
        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <div>
              <strong style={{ fontSize: 14 }}>Demand Forecast Unavailable</strong>
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
                {fc.reason || 'Awaiting fresh operational warehouse publication (within 45 minutes) and feature-hour arrivals.'}
              </p>
            </div>
            <Badge tone="warn">Source: {fc.model_source || 'unavailable'}</Badge>
          </div>
        </Surface>
      )}

      <CumulativeForecastChart
        title="Live Operational Demand Forecast"
        modelSource={fc?.model_source}
        unitLabel="requests"
        loading={forecast.loading}
        error={forecast.error}
        onRetry={onRetry}
        horizons={
          forecastAvailable
            ? [
                { horizonLabel: '+30 min', value: fc.expected_30m! },
                { horizonLabel: '+60 min', value: fc.expected_60m! },
                { horizonLabel: '+120 min', value: fc.expected_120m! },
              ]
            : []
        }
      />
      {fc && (
        <div style={{ fontSize: 12, color: 'var(--viq-text-muted)', display: 'flex', gap: 16, flexWrap: 'wrap' }}>
          <span>Status: <strong>{fc.status || (forecastAvailable ? 'available' : 'unavailable')}</strong></span>
          <span>Schema: <strong>{fc.feature_schema_version || 'pit-1'}</strong></span>
          <span>Feature as of: <strong>{formatUtc(fc.feature_as_of)}</strong></span>
          <span>Predicted at: <strong>{formatUtc(fc.predicted_at)}</strong></span>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 16 }}>
        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <strong style={{ fontSize: 14 }}>Operational Retrieval ETA Estimator</strong>
            <Badge tone="neutral">Travel Estimate Only</Badge>
          </div>
          <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
            Uses 0.75 × walking seconds + driving seconds + 45s. Excludes queue delay and customer handover.
          </p>
          <form onSubmit={handleComputeEta} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <label style={{ fontSize: 12, fontWeight: 600 }}>
              Active Retrieval Session (optional)
              <select
                value={etaSessionId}
                onChange={(e) => setEtaSessionId(e.target.value)}
                style={{ width: '100%', marginTop: 4, padding: '8px 10px', borderRadius: 8 }}
              >
                <option value="">Hypothetical travel inputs</option>
                {retrievalSessions.map((s) => (
                  <option key={s.session_id} value={s.session_id}>
                    {s.ticket_code} · {s.registration_number} ({s.session_status})
                  </option>
                ))}
              </select>
            </label>
            {!etaSessionId && (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Walking (sec)
                  <input
                    type="number"
                    min={0}
                    value={walkSec}
                    onChange={(e) => setWalkSec(e.target.value)}
                    style={{ width: '100%', marginTop: 4, padding: '7px 9px', borderRadius: 8 }}
                  />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Driving (sec)
                  <input
                    type="number"
                    min={0}
                    value={driveSec}
                    onChange={(e) => setDriveSec(e.target.value)}
                    style={{ width: '100%', marginTop: 4, padding: '7px 9px', borderRadius: 8 }}
                  />
                </label>
              </div>
            )}
            <Button type="submit" disabled={!token || etaLoading}>
              {etaLoading ? 'Estimating…' : 'Estimate Retrieval ETA'}
            </Button>
          </form>
          {etaError && (
            <p style={{ margin: '10px 0 0', fontSize: 12.5, color: 'var(--viq-danger)' }}>{etaError}</p>
          )}
          {etaResult && (
            <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--viq-border)', fontSize: 12.5 }}>
              <div>
                Estimated travel: <strong>{formatNum(etaResult.estimated_minutes, ' min')}</strong> ·
                Upper bound: <strong>{formatNum(etaResult.p90_upper_minutes, ' min')}</strong>
              </div>
              <div style={{ color: 'var(--viq-text-muted)', marginTop: 4 }}>
                Source: {etaResult.model_source} · Predicted: {formatUtc(etaResult.predicted_at)}
              </div>
            </div>
          )}
        </Surface>

        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <strong style={{ fontSize: 14 }}>Advisory Shadow Optimization</strong>
            <Badge tone="warn">Advisory Only · Read-Only</Badge>
          </div>
          <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
            Snapshot recommendations cannot bypass Phase 3 custody or capacity checks.
          </p>
          {shadowError ? (
            <p style={{ margin: 0, fontSize: 12.5, color: 'var(--viq-text-muted)' }}>{shadowError}</p>
          ) : !shadow ? (
            <Skeleton height={84} />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 12.5 }}>
              <div>
                Observed: <strong>{formatUtc(shadow.observed_at)}</strong> · Source: <strong>{shadow.source}</strong>
              </div>
              <div>
                Parking candidates: <strong>{(shadow.parking ?? []).length}</strong> · Unmatched:{' '}
                <strong>{(shadow.parking ?? []).filter((p) => !p.candidate_space_id).length}</strong>
              </div>
              <div>
                Dispatch candidates: <strong>{(shadow.dispatch ?? []).length}</strong> · Unmatched:{' '}
                <strong>{(shadow.dispatch ?? []).filter((d) => !d.candidate_valet_id).length}</strong>
              </div>
            </div>
          )}
          {mlStatus && (
            <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--viq-border)', fontSize: 12, color: 'var(--viq-text-muted)' }}>
              Optimization mode: <strong>{mlStatus.optimization_mode || 'advisory'}</strong> · Schema:{' '}
              <strong>{mlStatus.feature_schema_version || 'pit-1'}</strong> · Research-only models:{' '}
              <strong>{mlStatus.research_only_models === false ? 'No' : 'Yes'}</strong>
            </div>
          )}
        </Surface>
      </div>

      <Surface>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, flexWrap: 'wrap', gap: 8 }}>
          <strong style={{ fontSize: 14 }}>Corrected Offline Research & Simulation Benchmarks</strong>
          <Badge tone="neutral">Offline Research Provenance · Not Live Telemetry</Badge>
        </div>
        <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
          Verified Phase 6 evaluation: facility mean retrieval MAE (162s) outperforms the research-only LightGBM model (283s).
          Across 180 paired simulation runs, the evaluation recorded trade-offs across workloads. In the event-surge scenario, mean collection wait increased from 362s (operational heuristic baseline) to 987s (optimized policy).
        </p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
          <BarComparisonChart
            title="Retrieval ETA MAE (Research Evaluation)"
            unitLabel="sec"
            items={[
              { label: 'Facility Mean Baseline', value: 162, tone: 'ok' },
              { label: 'LightGBM (Research-Only)', value: 283, tone: 'baseline' },
            ]}
          />
          <BarComparisonChart
            title="Event-Surge Collection Wait (Simulation)"
            unitLabel="sec"
            items={[
              { label: 'Operational Heuristic Baseline', value: 362, tone: 'baseline' },
              { label: 'Optimized Policy', value: 987, tone: 'accent' },
            ]}
          />
        </div>
      </Surface>
    </div>
  );
};

export const AnalyticsPage: React.FC<{
  token?: string;
  businessId?: string;
  role?: AuthUser['role'];
  facilities?: FacilityOccupancy[];
  historical: PanelState<HistoricalSummary | null>;
  onRetry: () => void;
}> = ({ token, businessId, role, facilities = [], historical, onRetry }) => {
  const defaults = defaultDateWindow();
  const [startDate, setStartDate] = useState(defaults.start);
  const [endDate, setEndDate] = useState(defaults.end);
  const [facilityId, setFacilityId] = useState('');
  const [source, setSource] = useState<'operational' | 'synthetic'>('operational');
  const [warehouse, setWarehouse] = useState<WarehouseAnalyticsResponse | null>(null);
  const [whLoading, setWhLoading] = useState(false);
  const [whError, setWhError] = useState<string | null>(null);
  const [whUnavailable, setWhUnavailable] = useState(false);

  const loadWarehouse = useCallback(async () => {
    if (!token) return;
    setWhLoading(true);
    setWhError(null);
    setWhUnavailable(false);
    try {
      const res = await api.getWarehouseAnalytics(token, {
        start_date: startDate,
        end_date: endDate,
        business_id: businessId || undefined,
        facility_id: facilityId || undefined,
        source: role === 'SUPER_ADMIN' ? source : 'operational',
      });
      setWarehouse(res);
    } catch (err) {
      setWarehouse(null);
      if (err instanceof CommandApiError && err.status === 503) {
        setWhUnavailable(true);
      } else {
        setWhError(err instanceof Error ? err.message : 'Warehouse analytics unavailable');
      }
    } finally {
      setWhLoading(false);
    }
  }, [token, businessId, startDate, endDate, facilityId, source, role]);

  useEffect(() => {
    void loadWarehouse();
  }, [loadWarehouse]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader
        title="Business Analytics"
        subtitle="Published Gold warehouse analytics with UTC windows and operational/synthetic provenance"
        actions={
          warehouse && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <Badge tone={warehouse.quality_status === 'degraded' ? 'warn' : 'ok'}>
                Quality: {warehouse.quality_status || 'published'}
              </Badge>
              <Badge tone="neutral">Published: {formatUtc(warehouse.published_at)}</Badge>
            </div>
          )
        }
      />

      {token && (
        <Surface>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <label style={{ fontSize: 12, fontWeight: 600 }}>
              Start (UTC)
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                style={{ display: 'block', marginTop: 4, padding: '6px 8px', borderRadius: 8 }}
              />
            </label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>
              End (UTC)
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                style={{ display: 'block', marginTop: 4, padding: '6px 8px', borderRadius: 8 }}
              />
            </label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>
              Facility
              <select
                value={facilityId}
                onChange={(e) => setFacilityId(e.target.value)}
                style={{ display: 'block', marginTop: 4, padding: '7px 9px', borderRadius: 8 }}
              >
                <option value="">All facilities</option>
                {facilities.map((f) => (
                  <option key={f.facility_id} value={f.facility_id}>
                    {f.facility_name}
                  </option>
                ))}
              </select>
            </label>
            {role === 'SUPER_ADMIN' && (
              <label style={{ fontSize: 12, fontWeight: 600 }}>
                Source
                <select
                  value={source}
                  onChange={(e) => setSource(e.target.value as 'operational' | 'synthetic')}
                  style={{ display: 'block', marginTop: 4, padding: '7px 9px', borderRadius: 8 }}
                >
                  <option value="operational">Operational</option>
                  <option value="synthetic">Synthetic (Research)</option>
                </select>
              </label>
            )}
            <Button variant="secondary" onClick={() => void loadWarehouse()}>
              Apply Window
            </Button>
          </div>
        </Surface>
      )}

      {whLoading ? (
        <Skeleton height={110} />
      ) : warehouse ? (
        <>
          <KpiBand
            items={[
              {
                label: 'Retrieval Demand',
                value: warehouse.retrieval.demand,
                meta: `${warehouse.retrieval.eligible} eligible · ${warehouse.retrieval.outstanding} outstanding`,
              },
              {
                label: 'Retrieval Mean / P95',
                value: formatNum(warehouse.retrieval.mean_seconds, 's', 2),
                meta: `Median ${formatNum(warehouse.retrieval.median_seconds, 's', 2)} · P95 ${formatNum(warehouse.retrieval.p95_seconds, 's', 2)}`,
              },
              {
                label: 'SLA Compliance (300s)',
                value:
                  warehouse.retrieval.sla_compliance != null
                    ? `${Math.round(warehouse.retrieval.sla_compliance * 100)}%`
                    : '—',
                tone:
                  warehouse.retrieval.sla_compliance != null && warehouse.retrieval.sla_compliance >= 0.85
                    ? 'ok'
                    : 'neutral',
                meta: `${warehouse.retrieval.delayed} delayed`,
              },
              {
                label: 'Parking Assignments',
                value: warehouse.parking ? warehouse.parking.reduce((acc, p) => acc + p.assignments, 0) : '—',
                meta: warehouse.source === 'synthetic' ? 'Null for synthetic' : `${warehouse.parking?.length ?? 0} facilities`,
              },
            ]}
          />
          {warehouse.workforce && warehouse.workforce.length > 0 && (
            <Surface>
              <strong style={{ fontSize: 14 }}>Workforce Throughput</strong>
              <div style={{ marginTop: 10, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
                {warehouse.workforce.map((w) => (
                  <div key={w.task_type} style={{ padding: 10, border: '1px solid var(--viq-border)', borderRadius: 8, fontSize: 12.5 }}>
                    <strong>{w.task_type}</strong>
                    <div>Assigned: {w.assigned} · Completed: {w.completed}</div>
                    <div>Mean duration: {formatNum(w.mean_task_seconds, 's')}</div>
                  </div>
                ))}
              </div>
            </Surface>
          )}
        </>
      ) : (
        <>
          {whUnavailable && (
            <Surface>
              <strong style={{ fontSize: 13.5 }}>Warehouse Publication Pending (503 ANALYTICS_UNAVAILABLE)</strong>
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
                Showing legacy operational summary until the first Gold publication completes.
              </p>
            </Surface>
          )}
          {whError && <ErrorState message={whError} onRetry={() => void loadWarehouse()} />}
          {historical.loading ? (
            <Skeleton height={110} />
          ) : historical.error || !historical.data ? (
            <ErrorState message={historical.error || 'Historical analytics unavailable'} onRetry={onRetry} />
          ) : (
            <KpiBand
              items={[
                { label: 'Completed Sessions', value: historical.data.completed_sessions, timeWindow: 'All Time' },
                { label: 'Avg Parking Duration', value: historical.data.avg_parking_minutes, unit: 'min' },
                { label: 'Avg Retrieval Time', value: historical.data.avg_retrieval_minutes, unit: 'min' },
                { label: 'Digital Valet Tips', value: `₹${historical.data.total_tips_inr}`, meta: `${historical.data.tip_count} tips` },
              ]}
            />
          )}
        </>
      )}
    </div>
  );
};

export const DataPlatformPage: React.FC<{ token?: string }> = ({ token }) => {
  const [health, setHealth] = useState<PlatformHealthResponse | null>(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    if (!token) return;
    try {
      const res = await api.getPlatformHealth(token);
      setHealth(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load platform health');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;
    void loadHealth();
    const id = window.setInterval(() => {
      void loadHealth();
    }, 15000);
    return () => window.clearInterval(id);
  }, [token, loadHealth]);

  const freshnessSec = (() => {
    if (!health?.observed_at || !health?.spark?.batch?.latest_operational_event_timestamp) return null;
    const obs = new Date(health.observed_at).getTime();
    const latest = new Date(health.spark.batch.latest_operational_event_timestamp).getTime();
    if (Number.isNaN(obs) || Number.isNaN(latest)) return null;
    return Math.max(0, Math.round((obs - latest) / 1000));
  })();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader
        title="Data Platform Observatory"
        subtitle="Outbox relay, Kafka streaming, Spark Silver sink, and Gold warehouse publication health (15s poll)"
        actions={health && <Badge tone="neutral">Observed: {formatUtc(health.observed_at)}</Badge>}
      />
      {!token ? (
        <EmptyState
          title="Platform Administrator Credential Required"
          description="Sign in as SUPER_ADMIN to inspect GET /api/v1/platform/health."
        />
      ) : loading && !health ? (
        <Skeleton height={140} />
      ) : error && !health ? (
        <ErrorState message={error} onRetry={() => void loadHealth()} />
      ) : health ? (
        <>
          <Surface>
            <strong style={{ fontSize: 14 }}>Infrastructure & Pipeline Dependencies</strong>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
              <Badge tone={dependencyTone(health.database)}>Database: {health.database}</Badge>
              <Badge tone={dependencyTone(health.redis)}>Redis: {health.redis}</Badge>
              <Badge tone={dependencyTone(health.kafka)}>Kafka: {health.kafka}</Badge>
              <Badge tone={dependencyTone(health.relay?.status)}>Relay: {health.relay?.status || 'unknown'}</Badge>
              <Badge tone={dependencyTone(health.spark?.status)}>Spark: {health.spark?.status || 'unknown'}</Badge>
              {health.warehouse && (
                <Badge tone={dependencyTone(health.warehouse.status)}>Warehouse: {health.warehouse.status}</Badge>
              )}
            </div>
            {health.warehouse && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
                <Badge tone="neutral">Warehouse published: {formatUtc(health.warehouse.published?.finished_at)}</Badge>
                <Badge tone="neutral">Last publication attempt: {health.warehouse.last_run?.outcome ?? 'unknown'}</Badge>
                {health.warehouse.last_run?.quality?.checks && (
                  <Badge tone={dependencyTone(health.warehouse.status)}>
                    Quality findings: {Object.values(health.warehouse.last_run.quality.checks).reduce((count, check) => count + check.count, 0)}
                  </Badge>
                )}
              </div>
            )}
          </Surface>

          <KpiBand
            items={[
              {
                label: 'Outbox Pending',
                value: health.outbox.pending,
                meta: `Terminal: ${health.outbox.terminal} · Retries: ${health.outbox.retry_count}`,
              },
              {
                label: 'Oldest Pending Age',
                value: formatNum(health.outbox.oldest_pending_age_seconds, 's'),
                meta: `Legacy unconfirmed: ${health.outbox.legacy_unconfirmed}`,
              },
              {
                label: 'Last Confirmed Receipt',
                value: formatUtc(health.outbox.last_confirmed_publication_at),
              },
              {
                label: 'Operational Freshness',
                value: formatNum(freshnessSec, 's'),
                meta: health.spark?.batch?.batch_id != null ? `Batch #${health.spark.batch.batch_id}` : 'No batch yet',
              },
            ]}
          />

          {health.spark?.batch && (
            <Surface>
              <strong style={{ fontSize: 14 }}>
                Spark Sink Batch {health.spark.batch.batch_id != null ? `#${health.spark.batch.batch_id}` : '(Pending)'}
              </strong>
              <div style={{ marginTop: 8, fontSize: 12.5, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
                <div>Operational validated: <strong>{formatNum(health.spark.batch.operational_validated)}</strong></div>
                <div>Synthetic validated: <strong>{formatNum(health.spark.batch.synthetic_validated)}</strong></div>
                <div>Quarantined / Duplicates: <strong>{formatNum(health.spark.batch.quarantined)} / {formatNum(health.spark.batch.duplicates)}</strong></div>
                <div>Processing duration: <strong>{formatNum(health.spark.batch.batch_processing_seconds, 's')}</strong></div>
                <div>Input rows / Rate: <strong>{formatNum(health.spark.input_rows)} / {formatNum(health.spark.processed_rows_per_second, '/s')}</strong></div>
                <div>Latest operational event: <strong>{formatUtc(health.spark.batch.latest_operational_event_timestamp)}</strong></div>
              </div>
            </Surface>
          )}
        </>
      ) : null}
    </div>
  );
};

export const FeedbackPage: React.FC<{
  token?: string;
  businessId?: string;
  historical: PanelState<HistoricalSummary | null>;
}> = ({ token, businessId, historical }) => {
  const [reviews, setReviews] = useState<AnalyticsReviewsResponse | null>(null);
  const [whReviews, setWhReviews] = useState<WarehouseAnalyticsResponse['reviews']>(null);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastPublishedAt, setLastPublishedAt] = useState<string | null>(null);

  const loadFeedback = useCallback(async (targetOffset: number) => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [rList, rWh] = await Promise.allSettled([
        api.getAnalyticsReviews(token, { business_id: businessId || undefined, limit: 20, offset: targetOffset }),
        api.getWarehouseAnalytics(token, { business_id: businessId || undefined }),
      ]);
      if (rList.status === 'fulfilled') {
        if (lastPublishedAt && rList.value.published_at && rList.value.published_at !== lastPublishedAt && targetOffset > 0) {
          setOffset(0);
          return;
        }
        setLastPublishedAt(rList.value.published_at);
        setReviews(rList.value);
      } else {
        setError(rList.reason?.message || 'Unable to load warehouse reviews');
      }
      if (rWh.status === 'fulfilled') {
        setWhReviews(rWh.value.reviews);
      }
    } finally {
      setLoading(false);
    }
  }, [token, businessId, lastPublishedAt]);

  useEffect(() => {
    void loadFeedback(offset);
  }, [loadFeedback, offset]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader
        title="Customer Feedback"
        subtitle="Published 5-dimension guest satisfaction ratings (contact details & raw text omitted per contract)"
      />
      {(whReviews || historical.data) && (
        <KpiBand
          items={[
            { label: 'Total Reviews', value: whReviews?.review_count ?? historical.data?.review_count ?? 0 },
            { label: 'Overall Rating', value: formatNum(whReviews?.overall ?? historical.data?.avg_overall_rating, ' ★', 2), tone: 'ok' },
            { label: 'Waiting Time', value: formatNum(whReviews?.waiting_time, ' ★', 2) },
            { label: 'Staff Behavior', value: formatNum(whReviews?.staff_behavior, ' ★', 2) },
            { label: 'Vehicle Handling', value: formatNum(whReviews?.vehicle_handling, ' ★', 2) },
            { label: 'Communication', value: formatNum(whReviews?.communication, ' ★', 2) },
          ]}
        />
      )}

      {!token ? (
        <EmptyState
          title="Individual Review Feed Requires Session"
          description="Sign in to view published warehouse review rows."
        />
      ) : loading && !reviews ? (
        <Skeleton height={120} />
      ) : error && !reviews ? (
        <EmptyState title="Warehouse Reviews Unavailable" description={error} />
      ) : reviews && reviews.items.length === 0 ? (
        <EmptyState title="No Published Reviews in Window" description="Reviews will appear after the next Gold warehouse publication." />
      ) : reviews ? (
        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <strong style={{ fontSize: 14 }}>Published Review Ratings ({reviews.items.length})</strong>
            <span style={{ fontSize: 12, color: 'var(--viq-text-muted)' }}>Published: {formatUtc(reviews.published_at)}</span>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--viq-border)' }}>
                  <th style={{ padding: '6px 8px' }}>Reviewed (UTC)</th>
                  <th style={{ padding: '6px 8px' }}>Session</th>
                  <th style={{ padding: '6px 8px' }}>Overall</th>
                  <th style={{ padding: '6px 8px' }}>Wait</th>
                  <th style={{ padding: '6px 8px' }}>Staff</th>
                  <th style={{ padding: '6px 8px' }}>Handling</th>
                  <th style={{ padding: '6px 8px' }}>Comm</th>
                  <th style={{ padding: '6px 8px' }}>Retrieval</th>
                </tr>
              </thead>
              <tbody>
                {reviews.items.map((item) => (
                  <tr key={item.review_id} style={{ borderBottom: '1px solid var(--viq-border)' }}>
                    <td style={{ padding: '6px 8px' }}>{formatUtc(item.reviewed_at)}</td>
                    <td style={{ padding: '6px 8px', fontFamily: 'monospace' }}>{item.session_id.slice(0, 8)}</td>
                    <td style={{ padding: '6px 8px' }}>{item.overall_rating} ★</td>
                    <td style={{ padding: '6px 8px' }}>{item.waiting_time_rating}</td>
                    <td style={{ padding: '6px 8px' }}>{item.staff_behavior_rating}</td>
                    <td style={{ padding: '6px 8px' }}>{item.vehicle_handling_rating}</td>
                    <td style={{ padding: '6px 8px' }}>{item.communication_rating}</td>
                    <td style={{ padding: '6px 8px' }}>{formatNum(item.retrieval_seconds, 's')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 12 }}>
            <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - 20))}>
              Previous
            </Button>
            <Button
              variant="secondary"
              disabled={reviews.next_offset == null}
              onClick={() => {
                if (reviews.next_offset != null) setOffset(reviews.next_offset);
              }}
            >
              Next
            </Button>
          </div>
        </Surface>
      ) : null}
    </div>
  );
};
