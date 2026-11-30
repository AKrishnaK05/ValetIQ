import '@testing-library/jest-dom/vitest';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import {
  Dialog,
  EmptyState,
  ErrorState,
  KpiCard,
  LifecycleBadge,
  SchematicFacilityMap,
  ThemeProvider,
  ThemeSwitcher,
  VehicleSummaryCard,
  type ParkingBayData,
} from '../index';

beforeEach(() => {
  localStorage.clear();
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  });
});

describe('ThemeProvider & ThemeSwitcher', () => {
  it('recovers safely from invalid stored theme preference and switches themes', () => {
    localStorage.setItem('valetiq_ui_theme', 'invalid_value');
    render(
      <ThemeProvider>
        <ThemeSwitcher />
      </ThemeProvider>
    );
    expect(document.documentElement.getAttribute('data-viq-theme')).toBe('dark');

    fireEvent.click(screen.getByRole('button', { name: /Switch to Light theme/i }));
    expect(document.documentElement.getAttribute('data-viq-theme')).toBe('light');
    expect(localStorage.getItem('valetiq_ui_theme')).toBe('light');
  });
});

describe('Dialog Accessibility', () => {
  it('renders accessible dialog title and closes on Escape', () => {
    const onOpenChange = vi.fn();
    render(
      <Dialog open={true} onOpenChange={onOpenChange} title="Test Dialog">
        <button type="button">Inside Action</button>
      </Dialog>
    );
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText('Test Dialog')).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe('Operational & Parking Primitives', () => {
  it('renders KPI tabular metrics, status badges, empty and error states', () => {
    render(
      <>
        <KpiCard label="Active Sessions" value={18} unit="cars" timeWindow="Now" />
        <LifecycleBadge status="READY_FOR_PICKUP" />
        <EmptyState title="Nothing here" description="No active items" />
        <ErrorState message="Backend unreachable" />
      </>
    );
    expect(screen.getByText('18')).toBeInTheDocument();
    expect(screen.getByText('READY FOR PICKUP')).toBeInTheDocument();
    expect(screen.getByText('Nothing here')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Backend unreachable');
  });

  it('supports parking bay selection and restricts cross-tenant details', () => {
    const bays: ParkingBayData[] = [
      { spaceId: 'b1', label: 'A-01', zone: 'Z1', rowLabel: 'R1', state: 'OCCUPIED', vehicleSize: 'SEDAN', vehicleRegistration: 'DL01AB1234', sessionId: 'S1' },
      { spaceId: 'b2', label: 'A-02', zone: 'Z1', rowLabel: 'R1', state: 'OCCUPIED', vehicleSize: 'SUV', isCrossTenantRestricted: true },
    ];
    const onSelect = vi.fn();
    render(
      <SchematicFacilityMap
        facilityName="Facility A"
        bays={bays}
        selectedSpaceId="b2"
        onSelectBay={onSelect}
      />
    );
    expect(screen.getByText(/cross-tenant details restricted/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Bay A-01/i }));
    expect(onSelect).toHaveBeenCalledWith(bays[0]);
  });

  it('safely renders untrusted user-provided strings as plain text (no XSS)', () => {
    const payload = '<script>window.__xss=true</script>';
    render(
      <VehicleSummaryCard
        registrationNumber={payload}
        model="Test Model"
        category="SEDAN"
      />
    );
    expect(screen.getByText(payload)).toBeInTheDocument();
    expect((window as unknown as { __xss?: boolean }).__xss).toBeUndefined();
  });
});
