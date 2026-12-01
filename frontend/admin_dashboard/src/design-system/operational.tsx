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
  icon?: React.ReactNode;
}

export const KpiCard: React.FC<KpiCardProps> = ({
  label,
  value,
  unit,
  meta,
  timeWindow,
  hero = false,
  tone,
  icon,
}) => (
  <Surface elevated={hero} style={{ padding: '16px 18px' }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 500, color: 'var(--viq-text-secondary)' }}>
        {icon && <span style={{ color: 'var(--viq-text-muted)', display: 'inline-flex' }}>{icon}</span>}
        <span>{label}</span>
      </span>
      {timeWindow && <Badge tone="neutral">{timeWindow}</Badge>}
    </div>
    <div
      className="viq-tabular"
      style={{
        fontSize: 'clamp(28px, 2.5vw, 34px)',
        lineHeight: 1.1,
        fontWeight: 700,
        letterSpacing: '-0.03em',
        marginTop: 10,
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
        <span style={{ fontSize: 13.5, fontWeight: 500, color: 'var(--viq-text-secondary)', marginLeft: 6, letterSpacing: '0' }}>
          {unit}
        </span>
      )}
    </div>
    {meta && <div style={{ fontSize: 12, lineHeight: 1.4, color: 'var(--viq-text-muted)', marginTop: 6 }}>{meta}</div>}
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
            borderRadius: 'var(--viq-radius-md)',
            background: 'var(--viq-bg-surface)',
            border: '1px solid var(--viq-border-subtle)',
            borderLeft: `3px solid ${ex.severity === 'danger' ? 'var(--viq-danger)' : 'var(--viq-warn)'}`,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13 }}>
            <Badge tone={ex.severity}>{ex.tag}</Badge>
            <span style={{ color: 'var(--viq-text-primary)', fontWeight: 500 }}>{ex.summary}</span>
          </div>
          {ex.actionLabel && ex.onAction && (
            <Button size="sm" variant="secondary" onClick={ex.onAction}>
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
  reserved?: number;
  blocked?: number;
  available?: number;
}> = ({ facilityName, occupied, total, reserved = 0, blocked = 0, available }) => {
  const safeTotal = Math.max(total, 1);
  const used = occupied + reserved;
  const pct = Math.min(100, Math.round((used / safeTotal) * 100));
  const free = available ?? Math.max(0, total - occupied - reserved - blocked);

  const occPct = (occupied / safeTotal) * 100;
  const resvPct = (reserved / safeTotal) * 100;
  const blkPct = (blocked / safeTotal) * 100;

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontSize: 13 }}>
        <span style={{ fontWeight: 600, color: 'var(--viq-text-primary)' }}>{facilityName}</span>
        <strong className="viq-tabular" style={{ fontSize: 13, color: 'var(--viq-text-primary)' }}>
          {used} / {total} ({pct}%)
        </strong>
      </div>
      <div
        role="progressbar"
        aria-label={`${facilityName} occupancy`}
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        style={{
          display: 'flex',
          height: 8,
          background: 'var(--viq-bg-surface-2)',
          borderRadius: 'var(--viq-radius-pill)',
          marginTop: 7,
          overflow: 'hidden',
          gap: 1,
        }}
      >
        {occupied > 0 && <div style={{ width: `${occPct}%`, height: '100%', background: 'var(--viq-accent)' }} title={`Occupied: ${occupied}`} />}
        {reserved > 0 && <div style={{ width: `${resvPct}%`, height: '100%', background: 'var(--viq-warn)' }} title={`Reserved: ${reserved}`} />}
        {blocked > 0 && <div style={{ width: `${blkPct}%`, height: '100%', background: 'var(--viq-chart-baseline)' }} title={`Blocked: ${blocked}`} />}
      </div>
      <div className="viq-tabular" style={{ display: 'flex', gap: 12, flexWrap: 'wrap', fontSize: 11.5, color: 'var(--viq-text-muted)', marginTop: 6 }}>
        <span>{occupied} occ</span>
        <span>{reserved} resv</span>
        <span>{free} free</span>
        <span>{blocked} blocked</span>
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
  freshness?: 'fresh' | 'stale' | 'unavailable';
}> = ({ connected, lastSyncedLabel, freshness }) => {
  const effectiveFresh = freshness ? freshness === 'fresh' : connected;
  const dotColor = effectiveFresh
    ? connected
      ? 'var(--viq-ok)'
      : 'var(--viq-warn)'
    : freshness === 'stale'
    ? 'var(--viq-warn)'
    : 'var(--viq-danger)';

  const text = freshness
    ? freshness === 'fresh'
      ? `${connected ? 'Live' : 'Synced'} · ${lastSyncedLabel}`
      : freshness === 'stale'
      ? `Stale · ${lastSyncedLabel}`
      : `Unavailable · ${lastSyncedLabel}`
    : connected
    ? `Live · ${lastSyncedLabel}`
    : `Stale · ${lastSyncedLabel}`;

  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 6,
        fontSize: 12,
        fontWeight: 500,
        color: 'var(--viq-text-secondary)',
      }}
    >
      {effectiveFresh && connected ? (
        <ShieldCheck size={14} aria-hidden="true" style={{ color: dotColor }} />
      ) : (
        <AlertCircle size={14} aria-hidden="true" style={{ color: dotColor }} />
      )}
      <span className="viq-tabular">{text}</span>
    </span>
  );
};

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
