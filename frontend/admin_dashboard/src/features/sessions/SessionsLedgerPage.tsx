import React from 'react';
import { Button, DataTable, LifecycleBadge, PageHeader, VehicleIdentifier } from '../../design-system';
import type { PanelState } from '../../hooks/useCommandData';
import type { ValetSessionItem } from '../../types';

export const SessionsLedgerPage: React.FC<{
  sessions: PanelState<ValetSessionItem[]>;
  onInspect: (s: ValetSessionItem) => void;
  onRetry: () => void;
}> = ({ sessions, onInspect, onRetry }) => (
  <div>
    <PageHeader
      title="Vehicle Sessions Ledger"
      subtitle="Searchable active and completed sessions for the selected venue"
    />
    <DataTable
      caption="Vehicle sessions ledger"
      rows={sessions.data}
      loading={sessions.loading}
      error={sessions.error}
      onRetry={onRetry}
      getRowId={(s) => s.session_id}
      searchPlaceholder="Search ticket, plate, or customer..."
      matchesSearch={(s, q) =>
        s.ticket_code.toLowerCase().includes(q) ||
        (s.registration_number || '').toLowerCase().includes(q) ||
        (s.customer_name || '').toLowerCase().includes(q)
      }
      filterOptions={[
        { value: 'ALL', label: 'All Statuses' },
        { value: 'PARKED', label: 'Parked' },
        { value: 'COMPLETED', label: 'Completed' },
        { value: 'CANCELLED', label: 'Cancelled' },
      ]}
      matchesFilter={(s, f) => s.session_status === f}
      columns={[
        {
          key: 'ticket',
          header: 'Ticket & Plate',
          sortValue: (s) => s.ticket_code,
          render: (s) => <VehicleIdentifier ticketCode={s.ticket_code} registrationNumber={s.registration_number || 'N/A'} />,
        },
        {
          key: 'channel',
          header: 'Channel',
          render: (s) => s.request_channel || 'QR_WEB',
        },
        {
          key: 'requested',
          header: 'Requested At',
          sortValue: (s) => s.request_timestamp,
          render: (s) => (
            <span className="viq-tabular">
              {new Date(s.request_timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
            </span>
          ),
        },
        {
          key: 'status',
          header: 'Status',
          render: (s) => <LifecycleBadge status={s.session_status} />,
        },
      ]}
      renderRowActions={(s) => (
        <Button size="sm" onClick={() => onInspect(s)}>Inspect</Button>
      )}
    />
  </div>
);
