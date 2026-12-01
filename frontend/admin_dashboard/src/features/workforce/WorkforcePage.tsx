import React from 'react';
import { Badge, DataTable, PageHeader, StatusIndicator } from '../../design-system';
import type { PanelState } from '../../hooks/useCommandData';
import type { ValetItem } from '../../types';

export const WorkforcePage: React.FC<{
  valets: PanelState<ValetItem[]>;
  onRetry: () => void;
}> = ({ valets, onRetry }) => (
  <div>
    <PageHeader
      title="Valet Workforce"
      subtitle="Shift availability, active assignments, and active-transit GPS state"
    />
    <DataTable
      caption="Valet staff roster"
      rows={valets.data}
      loading={valets.loading}
      error={valets.error}
      onRetry={onRetry}
      getRowId={(v) => v.valet_id}
      searchPlaceholder="Search valet name..."
      matchesSearch={(v, q) => v.employee_name.toLowerCase().includes(q)}
      columns={[
        {
          key: 'name',
          header: 'Valet Staff',
          sortValue: (v) => v.employee_name,
          render: (v) => <strong>{v.employee_name}</strong>,
        },
        {
          key: 'exp',
          header: 'Experience',
          render: (v) => <Badge tone="neutral">{v.experience_level}</Badge>,
        },
        {
          key: 'status',
          header: 'Availability',
          render: (v) => (
            <StatusIndicator
              tone={v.availability_status === 'AVAILABLE' ? 'ok' : v.availability_status === 'ON_BREAK' ? 'neutral' : 'accent'}
              label={v.availability_status}
            />
          ),
        },
        {
          key: 'tasks',
          header: 'Active Tasks',
          sortValue: (v) => v.active_assignment_count,
          render: (v) => <span className="viq-tabular">{v.active_assignment_count}</span>,
        },
        {
          key: 'rating',
          header: 'Avg Rating',
          sortValue: (v) => v.avg_rating,
          render: (v) => <span className="viq-tabular">{v.avg_rating.toFixed(2)} ★</span>,
        },
        {
          key: 'gps',
          header: 'Active-Transit GPS',
          render: (v) =>
            v.gps_tracking_active ? (
              <Badge tone="ok">
                {v.current_lat != null ? `${v.current_lat.toFixed(4)}, ${v.current_lng?.toFixed(4)}` : 'Armed (Active Trip)'}
              </Badge>
            ) : (
              <Badge tone="neutral">Paused (At Rest)</Badge>
            ),
        },
      ]}
    />
  </div>
);
