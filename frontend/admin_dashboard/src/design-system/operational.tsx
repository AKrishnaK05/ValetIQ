import React from 'react';
import { AlertCircle, Clock, MapPin, ShieldCheck, UserCheck } from 'lucide-react';
import { Badge, Button, StatusIndicator, Surface, type SemanticTone } from './primitives';

export interface KpiCardProps {
  label: string;
  value: string | number;
  unit?: string;
  meta?: string;
  timeWindow?: string;
  hero?: boolean;
  tone?: SemanticTone;
}

export const KpiCard: React.FC<KpiCardProps> = ({
  label,
  value,
  unit,
  meta,
  timeWindow,
  hero = false,
  tone,
}) => (
  <Surface elevated={hero}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
      <span style={{ fontSize: 11.5, fontWeight: 500, color: 'var(--viq-text-secondary)' }}>{label}</span>
      {timeWindow && <Badge tone="neutral">{timeWindow}</Badge>}
    </div>
    <div
      className="viq-tabular"
      style={{
        fontSize: 28,
        fontWeight: 700,
        letterSpacing: '-0.025em',
        marginTop: 6,
        color:
          tone === 'ok'
            ? 'var(--viq-ok-text)'
            : tone === 'warn'
            ? 'var(--viq-warn-text)'
            : tone === 'danger'
            ? 'var(--viq-danger-text)'
            : 'var(--viq-text-primary)',
      }}
    >
      {value}
      {unit && (
        <span style={{ fontSize: 13.5, fontWeight: 500, color: 'var(--viq-text-secondary)', marginLeft: 5 }}>
          {unit}
        </span>
      )}
    </div>
    {meta && <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)', marginTop: 4 }}>{meta}</div>}
  </Surface>
);

export const KpiBand: React.FC<{ items: KpiCardProps[] }> = ({ items }) => (
  <div
    style={{
      display: 'grid',
      gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
      gap: 12,
    }}
  >
    {items.map((item) => (
      <KpiCard key={item.label} {...item} />
    ))}
  </div>
);

export interface ExceptionItem {
  id: string;
  severity: 'danger' | 'warn';
  tag: string;
  summary: string;
  actionLabel?: string;
  onAction?: () => void;
}

export const ExceptionSummary: React.FC<{ items: ExceptionItem[] }> = ({ items }) => {
  if (items.length === 0) return null;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }} role="status">
      {items.map((ex) => (
        <div
          key={ex.id}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
            padding: '10px 14px',
            borderRadius: 'var(--viq-radius-lg)',
            background: ex.severity === 'danger' ? 'var(--viq-danger-soft)' : 'var(--viq-warn-soft)',
            border: `1px solid ${ex.severity === 'danger' ? 'var(--viq-danger)' : 'var(--viq-warn)'}`,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13 }}>
            <Badge tone={ex.severity}>{ex.tag}</Badge>
            <span style={{ color: 'var(--viq-text-primary)' }}>{ex.summary}</span>
          </div>
          {ex.actionLabel && ex.onAction && (
            <Button size="sm" onClick={ex.onAction}>
              {ex.actionLabel}
            </Button>
          )}
        </div>
      ))}
    </div>
  );
};

const LIFECYCLE_TONE: Record<string, SemanticTone> = {
  REQUESTED: 'accent',
  COLLECTION_ASSIGNED: 'accent',
  RECEIVED: 'info',
  PARKING_ASSIGNED: 'info',
  PARKED: 'ok',
  RETRIEVAL_REQUESTED: 'warn',
  RETRIEVAL_ASSIGNED: 'warn',
  RETRIEVING: 'warn',
  READY_FOR_PICKUP: 'warn',
  COMPLETED: 'ok',
  CANCELLED: 'neutral',
};

export const LifecycleBadge: React.FC<{ status: string }> = ({ status }) => (
  <StatusIndicator tone={LIFECYCLE_TONE[status] || 'neutral'} label={status.replace(/_/g, ' ')} />
);

export interface TimelineEntry {
  id: string;
  label: string;
  timestamp: string | null;
  completed: boolean;
  current?: boolean;
}

export const SessionTimeline: React.FC<{ entries: TimelineEntry[] }> = ({ entries }) => (
  <ol style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 10 }}>
    {entries.map((entry) => (
      <li key={entry.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
          <span
            aria-hidden="true"
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              background: entry.completed
                ? 'var(--viq-ok)'
                : entry.current
                ? 'var(--viq-accent)'
                : 'var(--viq-border-strong)',
            }}
          />
          <span style={{ fontWeight: entry.current || entry.completed ? 600 : 400 }}>{entry.label}</span>
        </span>
        <span className="viq-tabular" style={{ color: 'var(--viq-text-muted)', fontSize: 11.5 }}>
          {entry.timestamp || 'Pending'}
        </span>
      </li>
    ))}
  </ol>
);

export const VehicleIdentifier: React.FC<{
  registrationNumber: string;
  ticketCode?: string;
}> = ({ registrationNumber, ticketCode }) => (
  <span className="viq-tabular" style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontWeight: 700 }}>
    {ticketCode && <Badge tone="neutral">{ticketCode}</Badge>}
    <span>{registrationNumber}</span>
  </span>
);

export const VehicleSummaryCard: React.FC<{
  registrationNumber: string;
  model: string;
  category: string;
  color?: string | null;
  ticketCode?: string;
}> = ({ registrationNumber, model, category, color, ticketCode }) => (
  <Surface elevated>
    <VehicleIdentifier registrationNumber={registrationNumber} ticketCode={ticketCode} />
    <div style={{ fontSize: 13, color: 'var(--viq-text-secondary)', marginTop: 6 }}>
      {model} · {category}
      {color ? ` · ${color}` : ''}
    </div>
  </Surface>
);

export const FacilityCapacityIndicator: React.FC<{
  facilityName: string;
  occupied: number;
  total: number;
}> = ({ facilityName, occupied, total }) => {
  const safeTotal = Math.max(total, 1);
  const pct = Math.min(100, Math.round((occupied / safeTotal) * 100));
  const barColor = pct >= 85 ? 'var(--viq-warn)' : 'var(--viq-accent)';
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5 }}>
        <span>{facilityName}</span>
        <strong className="viq-tabular">
          {occupied} / {total} ({pct}%)
        </strong>
      </div>
      <div
        role="progressbar"
        aria-label={`${facilityName} occupancy`}
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        style={{
          height: 6,
          background: 'var(--viq-bg-surface-2)',
          borderRadius: 'var(--viq-radius-pill)',
          marginTop: 6,
          overflow: 'hidden',
        }}
      >
        <div style={{ width: `${pct}%`, height: '100%', background: barColor }} />
      </div>
    </div>
  );
};

export const ValetAvailabilityIndicator: React.FC<{
  available: number;
  total: number;
  statusLabel?: string;
}> = ({ available, total, statusLabel }) => (
  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5 }}>
    <UserCheck size={14} aria-hidden="true" style={{ color: 'var(--viq-ok-text)' }} />
    <span className="viq-tabular">
      <strong>{available}</strong> / {total} {statusLabel || 'available'}
    </span>
  </span>
);

export const RetrievalEtaDisplay: React.FC<{ etaSec: number | null }> = ({ etaSec }) => {
  if (etaSec === null || etaSec === undefined) {
    return <span style={{ fontSize: 12, color: 'var(--viq-text-muted)' }}>ETA pending</span>;
  }
  const mins = Math.max(1, Math.round(etaSec / 60));
  return (
    <Badge tone="info">
      <Clock size={12} aria-hidden="true" />
      <span>~{mins} min</span>
    </Badge>
  );
};

export const DataFreshnessIndicator: React.FC<{
  connected: boolean;
  lastSyncedLabel: string;
}> = ({ connected, lastSyncedLabel }) => (
  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--viq-text-secondary)' }}>
    {connected ? (
      <ShieldCheck size={14} aria-hidden="true" style={{ color: 'var(--viq-ok)' }} />
    ) : (
      <AlertCircle size={14} aria-hidden="true" style={{ color: 'var(--viq-danger)' }} />
    )}
    <span>{connected ? `Live · ${lastSyncedLabel}` : `Stale · ${lastSyncedLabel}`}</span>
  </span>
);

export interface ActivityEvent {
  id: string;
  timestamp: string;
  summary: string;
  facility?: string;
}

export const ActivityFeed: React.FC<{ events: ActivityEvent[] }> = ({ events }) => (
  <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
    {events.map((ev) => (
      <li key={ev.id} style={{ fontSize: 12.5, color: 'var(--viq-text-secondary)', display: 'flex', gap: 8 }}>
        <span className="viq-tabular" style={{ fontWeight: 600, color: 'var(--viq-text-primary)' }}>
          {ev.timestamp}
        </span>
        <span>{ev.summary}</span>
        {ev.facility && (
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3, color: 'var(--viq-text-muted)' }}>
            <MapPin size={11} aria-hidden="true" />
            {ev.facility}
          </span>
        )}
      </li>
    ))}
  </ul>
);
