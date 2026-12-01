import React from 'react';
import {
  Button,
  DataTable,
  LifecycleBadge,
  PageHeader,
  Tabs,
  VehicleIdentifier,
} from '../../design-system';
import type { PanelState } from '../../hooks/useCommandData';
import type { ValetSessionItem } from '../../types';

interface LiveOpsPageProps {
  sessions: PanelState<ValetSessionItem[]>;
  onInspect: (s: ValetSessionItem) => void;
  onRetrieve: (s: ValetSessionItem) => void;
  onMarkReady: (s: ValetSessionItem) => void;
  onWalkIn: () => void;
  onRetry: () => void;
}

export const LiveOpsPage: React.FC<LiveOpsPageProps> = ({
  sessions,
  onInspect,
  onRetrieve,
  onMarkReady,
  onWalkIn,
  onRetry,
}) => {
  const [tab, setTab] = React.useState('ACTIVE');
  const activeRows = sessions.data.filter((s) => s.session_status !== 'COMPLETED' && s.session_status !== 'CANCELLED');

  const filtered = activeRows.filter((s) => {
    if (tab === 'WAITING') return s.session_status === 'REQUESTED' || s.session_status === 'COLLECTION_ASSIGNED';
    if (tab === 'PARKED') return s.session_status === 'PARKED';
    if (tab === 'RETRIEVING') return ['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP'].includes(s.session_status);
    return true;
  });

  return (
    <div>
      <PageHeader
        title="Live Operations Dispatch"
        subtitle="Active valet requests, parked custody, and retrieval queue"
        actions={
          <Button variant="primary" onClick={onWalkIn}>
            + Walk-in Request
          </Button>
        }
      />
      <div style={{ marginBottom: 12 }}>
        <Tabs
          activeId={tab}
          onChange={setTab}
          items={[
            { id: 'ACTIVE', label: `All Active (${activeRows.length})` },
            { id: 'RETRIEVING', label: 'Retrievals' },
            { id: 'WAITING', label: 'Waiting Collection' },
            { id: 'PARKED', label: 'Parked' },
          ]}
        />
      </div>

      <DataTable
        caption="Live operations queue"
        rows={filtered}
        loading={sessions.loading}
        error={sessions.error}
        onRetry={onRetry}
        getRowId={(s) => s.session_id}
        emptyTitle="No active vehicle sessions"
        emptyDescription="Guests can scan your Entrance QR, or staff can log a walk-in request."
        searchPlaceholder="Search ticket, plate, or guest..."
        matchesSearch={(s, q) =>
          s.ticket_code.toLowerCase().includes(q) ||
          (s.registration_number || '').toLowerCase().includes(q) ||
          (s.customer_name || '').toLowerCase().includes(q)
        }
        columns={[
          {
            key: 'ticket',
            header: 'Ticket & Plate',
            sortValue: (s) => s.ticket_code,
            render: (s) => <VehicleIdentifier ticketCode={s.ticket_code} registrationNumber={s.registration_number || 'N/A'} />,
          },
          {
            key: 'vehicle',
            header: 'Vehicle',
            render: (s) => <span>{s.vehicle_model || 'Vehicle'}</span>,
          },
          {
            key: 'slot',
            header: 'Assigned Slot',
            render: (s) =>
              s.parking_location
                ? `${s.parking_location.facility_name} · ${s.parking_location.zone}/${s.parking_location.slot_number}`
                : 'Unassigned',
          },
          {
            key: 'status',
            header: 'Lifecycle State',
            sortValue: (s) => s.session_status,
            render: (s) => <LifecycleBadge status={s.session_status} />,
          },
        ]}
        renderRowActions={(s) => (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <Button size="sm" onClick={() => onInspect(s)}>Inspect</Button>
            {s.session_status === 'PARKED' && (
              <Button size="sm" variant="primary" onClick={() => onRetrieve(s)}>Fetch Car</Button>
            )}
            {['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING'].includes(s.session_status) && (
              <Button size="sm" onClick={() => onMarkReady(s)}>Mark Ready</Button>
            )}
          </div>
        )}
      />
    </div>
  );
};
