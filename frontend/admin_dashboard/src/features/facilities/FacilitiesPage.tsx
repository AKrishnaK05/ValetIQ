import React, { useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorState,
  FacilityCapacityIndicator,
  Input,
  LoadingButton,
  PageHeader,
  SchematicFacilityMap,
  Select,
  Skeleton,
  Surface,
  type ParkingBayData,
} from '../../design-system';
import { api } from '../../api';
import type { PanelState } from '../../hooks/useCommandData';
import type { FacilityOccupancy, SpaceItem, ValetSessionItem } from '../../types';

interface FacilitiesPageProps {
  token: string;
  facilities: PanelState<FacilityOccupancy[]>;
  sessions: ValetSessionItem[];
  onInspectSession: (s: ValetSessionItem) => void;
  onAddSpaces: (facilityId: string, payload: { zone: string; row_label: string; start_slot: number; end_slot: number; vehicle_size_compatibility: string }) => Promise<void>;
  onRetry: () => void;
}

export const FacilitiesPage: React.FC<FacilitiesPageProps> = ({
  token,
  facilities,
  sessions,
  onInspectSession,
  onAddSpaces,
  onRetry,
}) => {
  const [selectedFacId, setSelectedFacId] = useState<string>('');
  const [spaces, setSpaces] = useState<SpaceItem[]>([]);
  const [spacesLoading, setSpacesLoading] = useState(false);
  const [selectedBayId, setSelectedBayId] = useState<string | null>(null);

  // Add Slots Dialog state
  const [addOpen, setAddOpen] = useState(false);
  const [zone, setZone] = useState('Zone C');
  const [rowLabel, setRowLabel] = useState('Row 1');
  const [startSlot, setStartSlot] = useState('1');
  const [endSlot, setEndSlot] = useState('5');
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    if (!selectedFacId && facilities.data.length > 0) {
      setSelectedFacId(facilities.data[0].facility_id);
    }
  }, [facilities.data, selectedFacId]);

  useEffect(() => {
    if (!selectedFacId) return;
    let cancelled = false;
    setSpacesLoading(true);
    api
      .getFacilitySpaces(token, selectedFacId, false)
      .then((res) => {
        if (!cancelled) setSpaces(res);
      })
      .catch(() => {
        if (!cancelled) setSpaces([]);
      })
      .finally(() => {
        if (!cancelled) setSpacesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, selectedFacId]);

  const activeFac = facilities.data.find((f) => f.facility_id === selectedFacId) || null;

  const bayData: ParkingBayData[] = spaces.map((sp) => {
    const matchedSession = sessions.find(
      (s) => s.parking_location?.space_id === sp.space_id && s.session_status !== 'COMPLETED' && s.session_status !== 'CANCELLED'
    );
    const occupiedByPartner = (sp.occupancy_status === 'OCCUPIED' || sp.occupancy_status === 'RESERVED') && !matchedSession;
    return {
      spaceId: sp.space_id,
      label: `${sp.zone}-${sp.slot_number}`,
      zone: sp.zone,
      rowLabel: sp.row_label,
      state: sp.occupancy_status as ParkingBayData['state'],
      vehicleSize: sp.vehicle_size_compatibility,
      vehicleRegistration: matchedSession?.registration_number,
      vehicleModel: matchedSession?.vehicle_model,
      sessionId: matchedSession?.session_id,
      isCrossTenantRestricted: occupiedByPartner,
    };
  });

  if (facilities.loading) return <Surface><Skeleton height={180} /></Surface>;
  if (facilities.error) return <ErrorState message={facilities.error} onRetry={onRetry} />;
  if (facilities.data.length === 0) {
    return <EmptyState title="No Linked Parking Facilities" description="Link a remote facility to manage bays." />;
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader
        title="Parking Facilities & Schematic Bay Map"
        subtitle="Shared-pool occupancy across linked remote facilities"
        actions={
          activeFac && (
            <Button variant="primary" onClick={() => setAddOpen(true)}>
              + Add 5 Slots to {activeFac.facility_name}
            </Button>
          )
        }
      />

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
        {facilities.data.map((f) => (
          <Surface key={f.facility_id} elevated={f.facility_id === selectedFacId}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <strong style={{ fontSize: 14 }}>{f.facility_name}</strong>
              <Badge tone="ok">{f.facility_status}</Badge>
            </div>
            <div style={{ fontSize: 12, color: 'var(--viq-text-muted)', marginBottom: 10 }}>
              Distance: {f.distance_meters ?? '—'}m · Cost: ₹{f.base_hourly_cost ?? 0}/hr
            </div>
            <FacilityCapacityIndicator
              facilityName="Total Pool Utilization"
              occupied={f.occupied_spaces + f.reserved_spaces}
              total={f.total_spaces}
            />
          </Surface>
        ))}
      </div>

      <Surface>
        <div style={{ maxWidth: 320, marginBottom: 14 }}>
          <Select
            label="Inspect Facility Bay Map"
            value={selectedFacId}
            onChange={(e) => {
              setSelectedFacId(e.target.value);
              setSelectedBayId(null);
            }}
            options={facilities.data.map((f) => ({ value: f.facility_id, label: f.facility_name }))}
          />
        </div>
        {spacesLoading ? (
          <Skeleton height={160} />
        ) : (
          <SchematicFacilityMap
            facilityName={activeFac?.facility_name || 'Facility'}
            bays={bayData}
            selectedSpaceId={selectedBayId}
            onSelectBay={(b) => setSelectedBayId(b.spaceId)}
            onInspectSession={(sid) => {
              const found = sessions.find((s) => s.session_id === sid);
              if (found) onInspectSession(found);
            }}
          />
        )}
      </Surface>

      <Dialog open={addOpen} onOpenChange={setAddOpen} title={`Bulk Add Slots (${activeFac?.facility_name || ''})`}>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!activeFac) return;
            setAdding(true);
            try {
              await onAddSpaces(activeFac.facility_id, {
                zone: zone.trim(),
                row_label: rowLabel.trim(),
                start_slot: Number(startSlot) || 1,
                end_slot: Number(endSlot) || 5,
                vehicle_size_compatibility: 'STANDARD',
              });
              setAddOpen(false);
            } finally {
              setAdding(false);
            }
          }}
          style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
        >
          <Input label="Zone Name" value={zone} onChange={(e) => setZone(e.target.value)} required />
          <Input label="Row Label" value={rowLabel} onChange={(e) => setRowLabel(e.target.value)} required />
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <Input label="Start Slot" type="number" min={1} value={startSlot} onChange={(e) => setStartSlot(e.target.value)} required />
            <Input label="End Slot" type="number" min={1} value={endSlot} onChange={(e) => setEndSlot(e.target.value)} required />
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <Button type="button" onClick={() => setAddOpen(false)}>Cancel</Button>
            <LoadingButton type="submit" variant="primary" loading={adding}>Add Slots</LoadingButton>
          </div>
        </form>
      </Dialog>
    </div>
  );
};
