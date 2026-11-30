import React, { useState } from 'react';
import {
  AlertDialog,
  Badge,
  BarComparisonChart,
  BrandLockup,
  BrandMark,
  Button,
  ConnectivityBanner,
  DataFreshnessIndicator,
  DataTable,
  Dialog,
  Drawer,
  EmptyState,
  ErrorState,
  ExceptionSummary,
  Input,
  KpiBand,
  LifecycleBadge,
  LoadingButton,
  PageHeader,
  SchematicFacilityMap,
  Select,
  Skeleton,
  Surface,
  Tabs,
  ThemeProvider,
  ThemeSwitcher,
  TimeSeriesChart,
  ToastRegion,
  type ParkingBayData,
} from './index';

const FIXTURE_BAYS: ParkingBayData[] = [
  { spaceId: '1', label: 'A-01', zone: 'Zone 1', rowLabel: 'Row 1', state: 'OCCUPIED', vehicleSize: 'SEDAN', vehicleRegistration: 'DL01AB1234', vehicleModel: 'Honda City', sessionId: 'S-1' },
  { spaceId: '2', label: 'A-02', zone: 'Zone 1', rowLabel: 'Row 1', state: 'AVAILABLE', vehicleSize: 'STANDARD' },
  { spaceId: '3', label: 'A-03', zone: 'Zone 1', rowLabel: 'Row 1', state: 'RESERVED', vehicleSize: 'SUV', vehicleRegistration: 'DL09CC8812', vehicleModel: 'BMW X5', sessionId: 'S-2' },
  { spaceId: '4', label: 'A-04', zone: 'Zone 1', rowLabel: 'Row 1', state: 'BLOCKED', vehicleSize: 'STANDARD' },
];

const ShowcaseInner: React.FC = () => {
  const [selectedBayId, setSelectedBayId] = useState<string | null>('1');
  const [dialogOpen, setDialogOpen] = useState(false);
  const [alertOpen, setAlertOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [tab, setTab] = useState('components');
  const [toast, setToast] = useState<string | null>(null);

  return (
    <div style={{ minHeight: '100vh', background: 'var(--viq-bg-canvas)', color: 'var(--viq-text-primary)', padding: 24, fontFamily: 'var(--viq-font-sans)' }}>
      <div style={{ maxWidth: 1200, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 18 }}>
        <div style={{ padding: '8px 12px', borderRadius: 8, background: 'var(--viq-accent-soft)', color: 'var(--viq-accent-text)', fontSize: 12, fontWeight: 600 }}>
          DEVELOPMENT-ONLY DESIGN SYSTEM SHOWCASE (Explicitly Labeled Fixture Data · Zero Production API Calls)
        </div>

        <PageHeader
          breadcrumbs={['ValetIQ', 'Design System', 'Phase 1']}
          title="ValetIQ Design System Foundation"
          subtitle="Unified Obsidian Control & Nordic Enterprise primitives"
          actions={<ThemeSwitcher />}
        />

        <Tabs
          activeId={tab}
          onChange={setTab}
          items={[
            { id: 'components', label: 'Brand & Primitives' },
            { id: 'operations', label: 'Operational & Charts' },
            { id: 'parking', label: 'Schematic Parking Map' },
          ]}
        />

        {tab === 'components' && (
          <>
            <Surface>
              <strong style={{ fontSize: 14 }}>Brand Assets & Variants</strong>
              <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap', alignItems: 'center', marginTop: 12 }}>
                <BrandLockup product="Command" variant="command" />
                <BrandLockup product="Guest" variant="guest" />
                <BrandLockup product="Crew" variant="crew" />
                <BrandMark variant="monochrome" />
                <BrandMark variant="print" />
              </div>
            </Surface>

            <Surface>
              <strong style={{ fontSize: 14 }}>Buttons, Inputs, Badges & Overlays</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
                <Button variant="primary" onClick={() => setDialogOpen(true)}>Open Dialog</Button>
                <Button variant="danger" onClick={() => setAlertOpen(true)}>Confirm Destructive</Button>
                <Button onClick={() => setDrawerOpen(true)}>Open Drawer</Button>
                <LoadingButton loading loadingText="Saving...">Save</LoadingButton>
                <LifecycleBadge status="PARKED" />
                <LifecycleBadge status="RETRIEVING" />
                <Badge tone="warn">Fixture</Badge>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 14 }}>
                <Input label="Registration Plate" placeholder="DL01AB1234" />
                <Select label="Category" options={[{ value: 'SEDAN', label: 'Sedan' }, { value: 'SUV', label: 'SUV' }]} />
              </div>
            </Surface>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
              <Surface><Skeleton height={24} /></Surface>
              <EmptyState title="Empty Fixture State" description="No sessions match filter." />
              <ErrorState message="Fixture error state example." onRetry={() => setToast('Retry triggered (fixture)')} />
            </div>
            <ConnectivityBanner connected={false} staleLabel="Last synced 2m ago" onRetry={() => setToast('Reconnect triggered (fixture)')} />
            <ToastRegion message={toast} />
          </>
        )}

        {tab === 'operations' && (
          <>
            <ExceptionSummary
              items={[{ id: '1', severity: 'danger', tag: 'FIXTURE SLA', summary: 'Example delayed retrieval banner', actionLabel: 'Inspect', onAction: () => setDrawerOpen(true) }]}
            />
            <KpiBand
              items={[
                { label: 'Fixture Active Sessions', value: 18, timeWindow: 'Now', hero: true },
                { label: 'Fixture Avg Retrieval', value: '3.8', unit: 'min', timeWindow: '2h' },
                { label: 'Fixture Occupancy', value: '60%', tone: 'warn' },
              ]}
            />
            <DataFreshnessIndicator connected lastSyncedLabel="2s ago" />
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 12 }}>
              <TimeSeriesChart
                title="Fixture Arrivals vs Forecast"
                unitLabel="veh/hr"
                data={[
                  { label: '18:00', actual: 9, forecast: 8 },
                  { label: '19:00', actual: 13, forecast: 12 },
                  { label: '20:00', actual: null, forecast: 14 },
                ]}
              />
              <BarComparisonChart
                title="Fixture Latency Comparison"
                unitLabel="sec"
                items={[
                  { label: 'Baseline', value: 1165, tone: 'baseline' },
                  { label: 'Optimized', value: 942, tone: 'accent' },
                ]}
              />
            </div>
            <DataTable
              caption="Fixture sessions"
              rows={[
                { id: '1', ticket: 'VIQ-482190', plate: 'DL01AB1234', status: 'RETRIEVING' },
                { id: '2', ticket: 'VIQ-331029', plate: 'HR26DK5501', status: 'PARKED' },
              ]}
              getRowId={(r) => r.id}
              matchesSearch={(r, q) => r.ticket.toLowerCase().includes(q) || r.plate.toLowerCase().includes(q)}
              columns={[
                { key: 'ticket', header: 'Ticket', sortValue: (r) => r.ticket, render: (r) => <strong className="viq-tabular">{r.ticket}</strong> },
                { key: 'plate', header: 'Plate', render: (r) => <span className="viq-tabular">{r.plate}</span> },
                { key: 'status', header: 'Status', render: (r) => <LifecycleBadge status={r.status} /> },
              ]}
            />
          </>
        )}

        {tab === 'parking' && (
          <SchematicFacilityMap
            facilityName="Fixture Facility A"
            bays={FIXTURE_BAYS}
            selectedSpaceId={selectedBayId}
            onSelectBay={(b) => setSelectedBayId(b.spaceId)}
            onInspectSession={() => setDrawerOpen(true)}
          />
        )}
      </div>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen} title="Fixture Dialog" description="Accessible focus-trapped dialog">
        <Button variant="primary" onClick={() => setDialogOpen(false)}>Close</Button>
      </Dialog>

      <AlertDialog
        open={alertOpen}
        onOpenChange={setAlertOpen}
        title="Confirm Destructive Action"
        description="This replaces window.confirm with an accessible dialog."
        confirmLabel="Confirm"
        destructive
        onConfirm={() => setToast('Confirmed destructive action (fixture)')}
      />

      <Drawer open={drawerOpen} onOpenChange={setDrawerOpen} title="Fixture Session Drawer">
        <p style={{ fontSize: 13 }}>Accessible slide-over drawer with Escape dismissal and focus restoration.</p>
      </Drawer>
    </div>
  );
};

export const DesignSystemShowcase: React.FC = () => (
  <ThemeProvider>
    <ShowcaseInner />
  </ThemeProvider>
);
