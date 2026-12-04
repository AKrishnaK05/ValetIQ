import React from 'react';
import { Ban, Car, CheckCircle2, Clock } from 'lucide-react';
import { Badge, Button, Surface } from './primitives';

export type BayOccupancyState = 'AVAILABLE' | 'OCCUPIED' | 'RESERVED' | 'BLOCKED';

export interface ParkingBayData {
  spaceId: string;
  label: string;
  zone: string;
  rowLabel: string;
  state: BayOccupancyState;
  vehicleSize: string;
  vehicleRegistration?: string | null;
  vehicleModel?: string | null;
  sessionId?: string | null;
  isCrossTenantRestricted?: boolean;
}

export const ParkingLegend: React.FC = () => (
  <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', fontSize: 11.5, color: 'var(--viq-text-secondary)' }}>
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <CheckCircle2 size={12} style={{ color: 'var(--viq-ok)' }} aria-hidden="true" /> Available
    </span>
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <Car size={12} style={{ color: 'var(--viq-accent-text)' }} aria-hidden="true" /> Occupied
    </span>
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <Clock size={12} style={{ color: 'var(--viq-warn-text)' }} aria-hidden="true" /> Reserved
    </span>
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <Ban size={12} style={{ color: 'var(--viq-text-muted)' }} aria-hidden="true" /> Blocked
    </span>
  </div>
);

export const ParkingBay: React.FC<{
  bay: ParkingBayData;
  selected: boolean;
  onSelect: (bay: ParkingBayData) => void;
}> = ({ bay, selected, onSelect }) => {
  const borderColor = selected
    ? 'var(--viq-accent)'
    : bay.state === 'AVAILABLE'
    ? 'var(--viq-ok)'
    : bay.state === 'RESERVED'
    ? 'var(--viq-warn)'
    : 'var(--viq-border-strong)';

  const subLabel =
    bay.state === 'BLOCKED'
      ? 'BLOCKED'
      : bay.isCrossTenantRestricted
      ? 'Partner'
      : bay.vehicleRegistration || bay.state;

  return (
    <button
      type="button"
      onClick={() => onSelect(bay)}
      aria-pressed={selected}
      aria-label={`Bay ${bay.label}, ${bay.state}${bay.vehicleRegistration ? `, ${bay.vehicleRegistration}` : ''}`}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 4,
        padding: '10px 8px',
        borderRadius: 'var(--viq-radius-md)',
        border: `${selected ? 2 : 1}px solid ${borderColor}`,
        background: selected
          ? 'var(--viq-accent-soft)'
          : bay.state === 'BLOCKED'
          ? 'var(--viq-bg-surface-2)'
          : 'var(--viq-bg-surface)',
        color: 'var(--viq-text-primary)',
        cursor: 'pointer',
        minWidth: 0,
      }}
    >
      <span className="viq-tabular" style={{ fontSize: 11.5, fontWeight: 700 }}>
        {bay.label}
      </span>
      {bay.state === 'AVAILABLE' && <CheckCircle2 size={15} style={{ color: 'var(--viq-ok)' }} aria-hidden="true" />}
      {bay.state === 'OCCUPIED' && <Car size={15} style={{ color: 'var(--viq-accent-text)' }} aria-hidden="true" />}
      {bay.state === 'RESERVED' && <Clock size={15} style={{ color: 'var(--viq-warn-text)' }} aria-hidden="true" />}
      {bay.state === 'BLOCKED' && <Ban size={15} style={{ color: 'var(--viq-text-muted)' }} aria-hidden="true" />}
      <span style={{ fontSize: 10.5, color: 'var(--viq-text-secondary)', maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
        {subLabel}
      </span>
    </button>
  );
};

export const ParkingAisle: React.FC<{ label?: string }> = ({ label = 'Driving Aisle' }) => (
  <div
    style={{
      margin: '10px 0',
      padding: '5px 10px',
      borderTop: '1px dashed var(--viq-border-strong)',
      borderBottom: '1px dashed var(--viq-border-strong)',
      fontSize: 10.5,
      letterSpacing: '0.06em',
      textTransform: 'uppercase',
      color: 'var(--viq-text-muted)',
      textAlign: 'center',
    }}
  >
    {label}
  </div>
);

export const ParkingZone: React.FC<{
  zoneName: string;
  bays: ParkingBayData[];
  selectedSpaceId: string | null;
  onSelectBay: (bay: ParkingBayData) => void;
}> = ({ zoneName, bays, selectedSpaceId, onSelectBay }) => {
  const mid = Math.ceil(bays.length / 2);
  const topRow = bays.slice(0, mid);
  const bottomRow = bays.slice(mid);

  return (
    <Surface elevated>
      <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 10 }}>{zoneName}</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(84px, 1fr))', gap: 8 }}>
        {topRow.map((b) => (
          <ParkingBay key={b.spaceId} bay={b} selected={b.spaceId === selectedSpaceId} onSelect={onSelectBay} />
        ))}
      </div>
      {bottomRow.length > 0 && (
        <>
          <ParkingAisle />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(84px, 1fr))', gap: 8 }}>
            {bottomRow.map((b) => (
              <ParkingBay key={b.spaceId} bay={b} selected={b.spaceId === selectedSpaceId} onSelect={onSelectBay} />
            ))}
          </div>
        </>
      )}
    </Surface>
  );
};

export const BayInspector: React.FC<{
  bay: ParkingBayData | null;
  onInspectSession?: (sessionId: string) => void;
}> = ({ bay, onInspectSession }) => {
  if (!bay) {
    return (
      <Surface>
        <strong style={{ fontSize: 14 }}>Bay Inspector</strong>
        <p style={{ fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
          Select any bay on the schematic map to inspect its status.
        </p>
      </Surface>
    );
  }

  return (
    <Surface>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <strong className="viq-tabular" style={{ fontSize: 15 }}>Bay {bay.label}</strong>
        <Badge tone={bay.state === 'AVAILABLE' ? 'ok' : bay.state === 'RESERVED' ? 'warn' : 'accent'}>
          {bay.state}
        </Badge>
      </div>
      <div style={{ marginTop: 12, fontSize: 12.5, display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div>Location: {bay.zone} · {bay.rowLabel}</div>
        <div>Size Compatibility: {bay.vehicleSize}</div>
        {bay.isCrossTenantRestricted ? (
          <div style={{ color: 'var(--viq-text-muted)' }}>
            Occupied by partner venue — cross-tenant details restricted.
          </div>
        ) : (
          <div>Vehicle: <strong>{bay.vehicleRegistration || 'None'}</strong> {bay.vehicleModel ? `(${bay.vehicleModel})` : ''}</div>
        )}
      </div>
      {bay.sessionId && !bay.isCrossTenantRestricted && onInspectSession && (
        <div style={{ marginTop: 14 }}>
          <Button size="sm" variant="primary" onClick={() => onInspectSession(bay.sessionId!)}>
            Inspect Session
          </Button>
        </div>
      )}
    </Surface>
  );
};

export const SchematicFacilityMap: React.FC<{
  facilityName: string;
  bays: ParkingBayData[];
  selectedSpaceId: string | null;
  onSelectBay: (bay: ParkingBayData) => void;
  onInspectSession?: (sessionId: string) => void;
}> = ({ facilityName, bays, selectedSpaceId, onSelectBay, onInspectSession }) => {
  const zones = Array.from(new Set(bays.map((b) => b.zone)));
  const selectedBay = bays.find((b) => b.spaceId === selectedSpaceId) || null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div>
          <strong style={{ fontSize: 14 }}>{facilityName}</strong>
          <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)' }}>
            Schematic layout — logical bay topology (not physical floor geometry)
          </div>
        </div>
        <ParkingLegend />
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 14 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {zones.map((z) => (
            <ParkingZone
              key={z}
              zoneName={z}
              bays={bays.filter((b) => b.zone === z)}
              selectedSpaceId={selectedSpaceId}
              onSelectBay={onSelectBay}
            />
          ))}
        </div>
        <BayInspector bay={selectedBay} onInspectSession={onInspectSession} />
      </div>
    </div>
  );
};
