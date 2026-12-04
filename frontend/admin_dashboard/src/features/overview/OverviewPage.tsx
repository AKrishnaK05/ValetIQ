import React from 'react';
import { Activity, Clock, ParkingSquare, UserCheck } from 'lucide-react';
import {
  ActivityFeed,
  Button,
  CumulativeForecastChart,
  EmptyState,
  ErrorState,
  ExceptionSummary,
  FacilityCapacityIndicator,
  KpiBand,
  LifecycleBadge,
  PageHeader,
  RetrievalEtaDisplay,
  Skeleton,
  Surface,
  type ExceptionItem,
} from '../../design-system';
import type { DemandForecast, PanelState } from '../../hooks/useCommandData';
import type { FacilityOccupancy, HistoricalSummary, LiveSummary, ValetSessionItem } from '../../types';

interface OverviewPageProps {
  venueName: string;
  live: PanelState<LiveSummary | null>;
  historical: PanelState<HistoricalSummary | null>;
  sessions: PanelState<ValetSessionItem[]>;
  facilities: PanelState<FacilityOccupancy[]>;
  forecast: PanelState<DemandForecast | null>;
  onInspectSession: (session: ValetSessionItem) => void;
  onNavigateLive: () => void;
  onNavigateMap: () => void;
  onRetry: () => void;
}

function formatElapsedShort(isoTimestamp: string): string {
  const diffMs = Math.max(0, Date.now() - new Date(isoTimestamp).getTime());
  const mins = Math.floor(diffMs / 60_000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  return `${hrs}h ${mins % 60}m ago`;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  venueName,
  live,
  historical,
  sessions,
  facilities,
  forecast,
  onInspectSession,
  onNavigateLive,
  onNavigateMap,
  onRetry,
}) => {
  const activeSessions = sessions.data.filter(
    (s) => s.session_status !== 'COMPLETED' && s.session_status !== 'CANCELLED'
  );
  const waitingCollectionCount = activeSessions.filter(
    (s) => s.session_status === 'REQUESTED' || s.session_status === 'COLLECTION_ASSIGNED'
  ).length;
  const custodyCount = activeSessions.length - waitingCollectionCount;

  const retrievalQueue = activeSessions.filter((s) =>
    ['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP'].includes(s.session_status)
  );

  // Build exceptions strictly from real API state; escalate to danger only when elapsed >= 5 min
  const exceptions: ExceptionItem[] = [];
  const unassignedRequests = activeSessions.filter(
    (s) => s.session_status === 'REQUESTED' || s.session_status === 'RETRIEVAL_REQUESTED'
  );
  if (unassignedRequests.length > 0) {
    const oldest = unassignedRequests[0];
    const elapsedMins = Math.floor(Math.max(0, Date.now() - new Date(oldest.request_timestamp).getTime()) / 60_000);
    exceptions.push({
      id: 'unassigned',
      severity: elapsedMins >= 5 ? 'danger' : 'warn',
      tag: 'UNASSIGNED',
      summary: `${unassignedRequests.length} active request(s) awaiting valet assignment (${oldest.ticket_code} · ${elapsedMins}m elapsed).`,
      actionLabel: 'Inspect',
      onAction: () => onInspectSession(oldest),
    });
  }

  const nearCapacity = facilities.data.filter((f) => f.occupancy_pct >= 85);
  nearCapacity.forEach((fac) => {
    exceptions.push({
      id: `cap-${fac.facility_id}`,
      severity: 'warn',
      tag: 'CAPACITY',
      summary: `${fac.facility_name} at ${fac.occupancy_pct}% occupancy (${fac.available_spaces} bays free).`,
      actionLabel: 'Facility Map',
      onAction: onNavigateMap,
    });
  });

  const totalSpaces = facilities.data.reduce((acc, f) => acc + f.total_spaces, 0);
  const occupiedSpaces = facilities.data.reduce((acc, f) => acc + f.occupied_spaces, 0);
  const reservedSpaces = facilities.data.reduce((acc, f) => acc + f.reserved_spaces, 0);
  const availableSpaces = facilities.data.reduce((acc, f) => acc + f.available_spaces, 0);
  const blockedSpaces = facilities.data.reduce((acc, f) => acc + f.blocked_spaces, 0);
  const poolOccupancyPct =
    totalSpaces > 0
      ? Math.round(((occupiedSpaces + reservedSpaces) / totalSpaces) * 100)
      : live.data?.parking_occupancy_pct ?? 0;

  const recentEvents = [...sessions.data]
    .sort((a, b) => new Date(b.request_timestamp).getTime() - new Date(a.request_timestamp).getTime())
    .slice(0, 5)
    .map((s) => ({
      id: s.session_id,
      timestamp: new Date(s.request_timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      summary: `${s.ticket_code} (${s.registration_number || 'Vehicle'}) · ${s.session_status.replace(/_/g, ' ')}`,
      facility: s.parking_location?.facility_name,
    }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader
        title={venueName}
        subtitle="Live venue operations, shared-pool bay capacity, and retrieval dispatch"
        actions={
          <>
            <Button variant="secondary" onClick={onNavigateMap}>Inspect Bay Map</Button>
            <Button variant="primary" onClick={onNavigateLive}>Live Operations</Button>
          </>
        }
      />

      {exceptions.length > 0 && <ExceptionSummary items={exceptions} />}

      {live.loading ? (
        <Skeleton height={104} />
      ) : live.error ? (
        <ErrorState message={live.error} onRetry={onRetry} />
      ) : (
        <KpiBand
          items={[
            {
              label: 'Active Venue Sessions',
              value: activeSessions.length,
              unit: 'sessions',
              timeWindow: 'Now',
              hero: true,
              icon: <Activity size={14} />,
              meta: `${custodyCount} in custody · ${waitingCollectionCount} awaiting collection`,
            },
            {
              label: 'Active Retrievals',
              value: live.data?.active_retrievals ?? retrievalQueue.length,
              timeWindow: 'Now',
              tone: retrievalQueue.length > 0 ? 'warn' : undefined,
              icon: <Clock size={14} />,
              meta: `Avg retrieval: ${historical.data ? `${historical.data.avg_retrieval_minutes} min` : 'Unavailable'}`,
            },
            {
              label: 'Linked Pool Bays',
              value: `${poolOccupancyPct}%`,
              timeWindow: 'Shared',
              icon: <ParkingSquare size={14} />,
              meta: `${occupiedSpaces} occ · ${reservedSpaces} resv · ${availableSpaces} free (of ${totalSpaces})`,
            },
            {
              label: 'Available Valets',
              value: live.data?.available_valets ?? 0,
              timeWindow: 'Shift',
              tone: 'ok',
              icon: <UserCheck size={14} />,
              meta: 'Ready for collection or retrieval dispatch',
            },
          ]}
        />
      )}

      <div className="viq-grid-main">
        <CumulativeForecastChart
          title="Arrival Demand Forecast"
          modelSource={forecast.data?.model_source}
          unitLabel="requests"
          loading={forecast.loading}
          error={forecast.error}
          onRetry={onRetry}
          horizons={
            forecast.data &&
            forecast.data.status !== 'unavailable' &&
            forecast.data.expected_30m != null &&
            forecast.data.expected_60m != null &&
            forecast.data.expected_120m != null
              ? [
                  { horizonLabel: '+30 min', value: forecast.data.expected_30m },
                  { horizonLabel: '+60 min', value: forecast.data.expected_60m },
                  { horizonLabel: '+120 min', value: forecast.data.expected_120m },
                ]
              : []
          }
        />

        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 600, letterSpacing: '-0.01em' }}>
              Linked Facility Capacity
            </h2>
            {totalSpaces > 0 && (
              <span className="viq-tabular" style={{ fontSize: 12, color: 'var(--viq-text-muted)' }}>
                {totalSpaces} total bays · {blockedSpaces} blocked
              </span>
            )}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14, marginTop: 14 }}>
            {facilities.loading ? (
              <Skeleton height={56} />
            ) : facilities.data.length === 0 ? (
              <EmptyState title="No Linked Facilities" description="Link a parking facility to view occupancy." />
            ) : (
              <>
                {facilities.data.map((f) => (
                  <FacilityCapacityIndicator
                    key={f.facility_id}
                    facilityName={f.facility_name}
                    occupied={f.occupied_spaces}
                    reserved={f.reserved_spaces}
                    blocked={f.blocked_spaces}
                    available={f.available_spaces}
                    total={f.total_spaces}
                  />
                ))}
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', fontSize: 11.5, color: 'var(--viq-text-muted)', paddingTop: 4, borderTop: '1px solid var(--viq-border-subtle)' }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: 'var(--viq-accent)' }} /> Occupied
                  </span>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: 'var(--viq-warn)' }} /> Reserved
                  </span>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: 'var(--viq-chart-baseline)' }} /> Blocked
                  </span>
                </div>
              </>
            )}
          </div>
        </Surface>
      </div>

      <div className="viq-grid-2">
        <Surface>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 600, letterSpacing: '-0.01em' }}>
              Retrieval Queue ({retrievalQueue.length})
            </h2>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 12 }}>
            {retrievalQueue.length === 0 ? (
              <div style={{ fontSize: 13, color: 'var(--viq-text-muted)', padding: '8px 0' }}>
                No active retrieval requests.
              </div>
            ) : (
              retrievalQueue.map((s) => (
                <div
                  key={s.session_id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 10,
                    flexWrap: 'wrap',
                    padding: '10px 12px',
                    borderRadius: 'var(--viq-radius-md)',
                    background: 'var(--viq-bg-surface-2)',
                    border: '1px solid var(--viq-border-subtle)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <strong className="viq-tabular" style={{ fontSize: 13 }}>{s.ticket_code}</strong>
                      <span style={{ fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
                        {s.vehicle_model || 'Vehicle'} · {s.registration_number || 'N/A'}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--viq-text-muted)', marginTop: 3 }}>
                      {s.parking_location ? `${s.parking_location.facility_name} · ${s.parking_location.row}-${s.parking_location.slot_number}` : 'Unassigned bay'} · {formatElapsedShort(s.request_timestamp)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <RetrievalEtaDisplay etaSec={s.estimated_retrieval_eta_sec} />
                    <LifecycleBadge status={s.session_status} />
                    <Button size="sm" variant="secondary" onClick={() => onInspectSession(s)}>Inspect</Button>
                  </div>
                </div>
              ))
            )}
          </div>
        </Surface>

        <Surface>
          <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 600, letterSpacing: '-0.01em' }}>
            Recent Session Activity
          </h2>
          <div style={{ marginTop: 12 }}>
            {recentEvents.length === 0 ? (
              <div style={{ fontSize: 13, color: 'var(--viq-text-muted)', padding: '8px 0' }}>
                No recent operational events recorded.
              </div>
            ) : (
              <ActivityFeed events={recentEvents} />
            )}
          </div>
        </Surface>
      </div>
    </div>
  );
};
