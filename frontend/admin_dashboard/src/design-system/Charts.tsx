import React, { useState } from 'react';
import { Button, EmptyState, ErrorState, Skeleton, Surface } from './primitives';

export interface TimeSeriesPoint {
  label: string;
  actual?: number | null;
  forecast?: number | null;
  lowerBound?: number | null;
  upperBound?: number | null;
}

export interface TimeSeriesChartProps {
  title: string;
  unitLabel: string;
  data: TimeSeriesPoint[];
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

/**
 * Accessible SVG time-series chart supporting observed vs forecast series,
 * optional uncertainty bands (rendered only when lowerBound & upperBound exist),
 * keyboard-focusable points, and a tabular data toggle.
 */
export const TimeSeriesChart: React.FC<TimeSeriesChartProps> = ({
  title,
  unitLabel,
  data,
  loading = false,
  error = null,
  onRetry,
}) => {
  const [showTable, setShowTable] = useState(false);
  const [activeTip, setActiveTip] = useState<{ label: string; x: number; y: number } | null>(null);

  if (loading) return <Surface><Skeleton height={180} /></Surface>;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (data.length === 0) {
    return <EmptyState title={title} description="No time-series observations available for this window." />;
  }

  const W = 540;
  const H = 190;
  const padL = 40;
  const padR = 20;
  const padT = 16;
  const padB = 28;
  const vals = data.flatMap((d) => [d.actual ?? 0, d.forecast ?? 0, d.upperBound ?? 0]);
  const maxVal = Math.max(5, ...vals);
  const stepX = data.length > 1 ? (W - padL - padR) / (data.length - 1) : 0;
  const yOf = (v: number) => H - padB - (v / maxVal) * (H - padT - padB);

  const hasBand = data.every((d) => d.lowerBound != null && d.upperBound != null);
  const bandPts = hasBand
    ? [
        ...data.map((d, i) => `${padL + i * stepX},${yOf(d.upperBound!)}`),
        ...data.slice().reverse().map((d, i) => `${padL + (data.length - 1 - i) * stepX},${yOf(d.lowerBound!)}`),
      ].join(' ')
    : '';

  const forecastPts = data
    .map((d, i) => (d.forecast != null ? `${padL + i * stepX},${yOf(d.forecast)}` : null))
    .filter(Boolean) as string[];
  const actualPts = data
    .map((d, i) => (d.actual != null ? `${padL + i * stepX},${yOf(d.actual)}` : null))
    .filter(Boolean) as string[];

  return (
    <Surface>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div>
          <strong style={{ fontSize: 14 }}>{title}</strong>
          <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)' }}>Unit: {unitLabel}</div>
        </div>
        <Button size="sm" onClick={() => setShowTable((s) => !s)}>
          {showTable ? 'Chart View' : 'Table View'}
        </Button>
      </div>

      {showTable ? (
        <div style={{ overflowX: 'auto', marginTop: 10 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
            <thead>
              <tr>
                <th scope="col" style={{ textAlign: 'left', padding: 6 }}>Time</th>
                <th scope="col" style={{ textAlign: 'right', padding: 6 }}>Observed ({unitLabel})</th>
                <th scope="col" style={{ textAlign: 'right', padding: 6 }}>Forecast ({unitLabel})</th>
              </tr>
            </thead>
            <tbody>
              {data.map((d) => (
                <tr key={d.label}>
                  <td style={{ padding: 6 }}>{d.label}</td>
                  <td className="viq-tabular" style={{ textAlign: 'right', padding: 6 }}>{d.actual ?? '—'}</td>
                  <td className="viq-tabular" style={{ textAlign: 'right', padding: 6 }}>{d.forecast ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ position: 'relative', marginTop: 10 }}>
          <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label={`${title} (${unitLabel})`}>
            {[0, 0.5, 1].map((frac) => {
              const v = Math.round(maxVal * frac);
              const y = yOf(v);
              return (
                <g key={frac}>
                  <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="var(--viq-border-subtle)" />
                  <text x={6} y={y + 4} fill="var(--viq-text-muted)" fontSize="10.5">{v}</text>
                </g>
              );
            })}
            {hasBand && <polygon points={bandPts} fill="var(--viq-chart-forecast)" opacity="0.14" />}
            {forecastPts.length > 1 && (
              <polyline fill="none" stroke="var(--viq-chart-forecast)" strokeWidth="2" strokeDasharray="4 4" points={forecastPts.join(' ')} />
            )}
            {actualPts.length > 1 && (
              <polyline fill="none" stroke="var(--viq-chart-actual)" strokeWidth="2.5" points={actualPts.join(' ')} />
            )}
            {data.map((d, i) => {
              const x = padL + i * stepX;
              const summary = `${d.label}: Observed ${d.actual ?? '—'} ${unitLabel}, Forecast ${d.forecast ?? '—'} ${unitLabel}`;
              return (
                <g key={d.label}>
                  <text x={x - 14} y={H - 6} fill="var(--viq-text-muted)" fontSize="10.5">{d.label}</text>
                  {d.forecast != null && (
                    <circle
                      tabIndex={0}
                      role="button"
                      aria-label={summary}
                      cx={x}
                      cy={yOf(d.forecast)}
                      r="5"
                      fill="var(--viq-chart-forecast)"
                      style={{ cursor: 'pointer' }}
                      onMouseEnter={() => setActiveTip({ label: summary, x, y: yOf(d.forecast!) })}
                      onFocus={() => setActiveTip({ label: summary, x, y: yOf(d.forecast!) })}
                      onMouseLeave={() => setActiveTip(null)}
                      onBlur={() => setActiveTip(null)}
                    />
                  )}
                  {d.actual != null && (
                    <circle
                      tabIndex={0}
                      role="button"
                      aria-label={summary}
                      cx={x}
                      cy={yOf(d.actual)}
                      r="5"
                      fill="var(--viq-chart-actual)"
                      style={{ cursor: 'pointer' }}
                      onMouseEnter={() => setActiveTip({ label: summary, x, y: yOf(d.actual!) })}
                      onFocus={() => setActiveTip({ label: summary, x, y: yOf(d.actual!) })}
                      onMouseLeave={() => setActiveTip(null)}
                      onBlur={() => setActiveTip(null)}
                    />
                  )}
                </g>
              );
            })}
          </svg>
          {activeTip && (
            <div
              role="status"
              style={{
                position: 'absolute',
                top: 8,
                right: 8,
                background: 'var(--viq-bg-elevated)',
                border: '1px solid var(--viq-border-strong)',
                borderRadius: 'var(--viq-radius-md)',
                padding: '6px 10px',
                fontSize: 11.5,
                color: 'var(--viq-text-primary)',
              }}
            >
              {activeTip.label}
            </div>
          )}
        </div>
      )}
    </Surface>
  );
};

export interface BarComparisonItem {
  label: string;
  value: number;
  tone?: 'baseline' | 'accent' | 'ok';
}

/**
 * Single-unit horizontal comparison chart (keeps incompatible units on separate charts).
 */
export const BarComparisonChart: React.FC<{
  title: string;
  unitLabel: string;
  items: BarComparisonItem[];
  subtitle?: string;
}> = ({ title, unitLabel, items, subtitle }) => {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <Surface>
      <strong style={{ fontSize: 14 }}>{title}</strong>
      {subtitle && <div style={{ fontSize: 11.5, color: 'var(--viq-text-muted)', marginTop: 2 }}>{subtitle}</div>}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 12 }}>
        {items.map((item) => {
          const pct = Math.round((item.value / max) * 100);
          const color =
            item.tone === 'ok'
              ? 'var(--viq-chart-actual)'
              : item.tone === 'accent'
              ? 'var(--viq-chart-forecast)'
              : 'var(--viq-chart-baseline)';
          return (
            <div key={item.label}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5 }}>
                <span>{item.label}</span>
                <strong className="viq-tabular">
                  {item.value} {unitLabel}
                </strong>
              </div>
              <div style={{ height: 8, background: 'var(--viq-bg-surface-2)', borderRadius: 999, marginTop: 4 }}>
                <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: 999 }} />
              </div>
            </div>
          );
        })}
      </div>
    </Surface>
  );
};

export const UtilizationGauge: React.FC<{
  label: string;
  used: number;
  total: number;
}> = ({ label, used, total }) => {
  const pct = Math.min(100, Math.round((used / Math.max(1, total)) * 100));
  return (
    <Surface>
      <div style={{ fontSize: 12, color: 'var(--viq-text-secondary)' }}>{label}</div>
      <div className="viq-tabular" style={{ fontSize: 26, fontWeight: 700, marginTop: 4 }}>{pct}%</div>
      <div style={{ fontSize: 12, color: 'var(--viq-text-muted)' }}>
        {used} / {total} bays active
      </div>
    </Surface>
  );
};
