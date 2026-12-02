import React from 'react';
import {
  Button,
  Drawer,
  LifecycleBadge,
  RetrievalEtaDisplay,
  SessionTimeline,
  Surface,
  VehicleSummaryCard,
} from '../../design-system';
import type { ValetSessionItem } from '../../types';
import { PrivateInspectionMedia } from './PrivateInspectionMedia';

interface SessionDrawerProps {
  token: string;
  session: ValetSessionItem | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onEdit: (session: ValetSessionItem) => void;
  onChangeSlot: (session: ValetSessionItem) => void;
  onRetrieve: (session: ValetSessionItem) => void;
  onMarkReady: (session: ValetSessionItem) => void;
  onPinHandover: (session: ValetSessionItem) => void;
  onCancel: (session: ValetSessionItem) => void;
  mutatingSessionId: string | null;
}

export const SessionDrawer: React.FC<SessionDrawerProps> = ({
  token,
  session,
  open,
  onOpenChange,
  onEdit,
  onChangeSlot,
  onRetrieve,
  onMarkReady,
  onPinHandover,
  onCancel,
  mutatingSessionId,
}) => {
  if (!session) return null;
  const isTerminal = session.session_status === 'COMPLETED' || session.session_status === 'CANCELLED';
  const busy = mutatingSessionId === session.session_id;

  const fmt = (iso?: string | null) =>
    iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : null;

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={`${session.ticket_code}`}
      description={`Channel: ${session.request_channel || 'QR_WEB'}`}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <LifecycleBadge status={session.session_status} />
        <RetrievalEtaDisplay etaSec={session.estimated_retrieval_eta_sec} />
      </div>

      <VehicleSummaryCard
        ticketCode={session.ticket_code}
        registrationNumber={session.registration_number || 'N/A'}
        model={session.vehicle_model || 'Vehicle'}
        category={session.vehicle_size || 'STANDARD'}
        color={session.vehicle_color}
      />

      <Surface elevated>
        <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)', fontWeight: 600 }}>CUSTOMER & LOCATION</div>
        <div style={{ fontSize: 13, marginTop: 6 }}>
          <strong>{session.customer_name || 'Guest'}</strong>
          {session.customer_phone && !session.customer_phone.startsWith('WEB-') ? ` · ${session.customer_phone}` : ''}
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--viq-text-secondary)', marginTop: 4 }}>
          {session.parking_location
            ? `${session.parking_location.facility_name} · ${session.parking_location.zone} / ${session.parking_location.row} / Slot ${session.parking_location.slot_number}`
            : 'No parking slot currently assigned'}
        </div>
      </Surface>

      <Surface elevated>
        <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)', fontWeight: 600, marginBottom: 8 }}>
          SESSION TIMELINE
        </div>
        <SessionTimeline
          entries={[
            { id: 'req', label: 'Requested', timestamp: fmt(session.request_timestamp), completed: true },
            { id: 'park', label: 'Parked', timestamp: fmt(session.parking_timestamp), completed: Boolean(session.parking_timestamp) },
            { id: 'done', label: 'Handover / Closed', timestamp: session.session_status === 'COMPLETED' ? 'Completed' : null, completed: session.session_status === 'COMPLETED' },
          ]}
        />
      </Surface>

      {session.inspection_photo_urls && session.inspection_photo_urls.length > 0 && (
        <PrivateInspectionMedia token={token} photoUrls={session.inspection_photo_urls} />
      )}

      {!isTerminal && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 'auto' }}>
          <Button size="sm" disabled={busy} onClick={() => onEdit(session)}>
            Edit Details
          </Button>
          {['PARKING_ASSIGNED', 'PARKED'].includes(session.session_status) && (
            <Button size="sm" disabled={busy} onClick={() => onChangeSlot(session)}>
              Change Slot
            </Button>
          )}
          {session.session_status === 'PARKED' && (
            <Button size="sm" variant="primary" disabled={busy} onClick={() => onRetrieve(session)}>
              Fetch Car
            </Button>
          )}
          {session.session_status === 'RETRIEVING' && (
            <Button size="sm" variant="primary" disabled={busy} onClick={() => onMarkReady(session)}>
              Mark Ready
            </Button>
          )}
          {['PARKED', 'RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP'].includes(session.session_status) && (
            <Button size="sm" disabled={busy} onClick={() => onPinHandover(session)}>
              PIN Handover
            </Button>
          )}
          {['REQUESTED', 'COLLECTION_ASSIGNED'].includes(session.session_status) && (
            <Button size="sm" variant="danger" disabled={busy} onClick={() => onCancel(session)}>
              Cancel Session
            </Button>
          )}
        </div>
      )}
    </Drawer>
  );
};
