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

export interface CumulativeForecastHorizon {
  horizonLabel: string;
  value: number;
}

export interface CumulativeForecastChartProps {
  title: string;
  modelSource?: string;
  unitLabel?: string;
  horizons: CumulativeForecastHorizon[];
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

/**
 * Scaled SVG cumulative horizon chart for ML demand predictions (+30m, +60m, +120m).
 * Renders honest axis ticks, cumulative trajectory + columns, accessible tooltips,
 * and a tabular toggle without fabricating intermediate points or confidence bands.
 */
export const CumulativeForecastChart: React.FC<CumulativeForecastChartProps> = ({
  title,
  modelSource,
  unitLabel = 'requests',
  horizons,
  loading = false,
  error = null,
  onRetry,
}) => {
  const [showTable, setShowTable] = useState(false);
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (loading) return <Surface><Skeleton height={210} /></Surface>;
  if (error) return <ErrorState title={`${title} Unavailable`} message={error} onRetry={onRetry} />;
  if (horizons.length === 0) {
    return <EmptyState title={title} description="No demand forecast horizons returned by the prediction service." />;
  }

  const W = 520;
  const H = 200;
  const padL = 42;
  const padR = 24;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const rawMax = Math.max(4, ...horizons.map((h) => h.value));
  const yMax = Math.ceil(rawMax / 5) * 5;
  const ticks = [0, Math.round(yMax * 0.5), yMax];
  const yOf = (v: number) => padT + plotH - (v / yMax) * plotH;
  const slotW = plotW / horizons.length;
  const xCenter = (i: number) => padL + slotW * i + slotW / 2;

  const linePts = horizons.map((h, i) => `${xCenter(i)},${yOf(h.value)}`).join(' ');

  return (
    <Surface>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 15.5, fontWeight: 600, letterSpacing: '-0.01em' }}>{title}</h2>
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                padding: '2px 7px',
                borderRadius: 'var(--viq-radius-pill)',
                background: 'var(--viq-accent-soft)',
                color: 'var(--viq-accent-text)',
              }}
            >
              Cumulative Forecast
            </span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--viq-text-muted)', marginTop: 3 }}>
            {modelSource ? `Model: ${modelSource} · ` : ''}Cumulative expected {unitLabel} from now
          </div>
        </div>
        <Button size="sm" variant="ghost" onClick={() => setShowTable((s) => !s)}>
          {showTable ? 'Chart' : 'Table'}
        </Button>
      </div>

      {showTable ? (
        <div style={{ overflowX: 'auto', marginTop: 12 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--viq-border-subtle)', color: 'var(--viq-text-secondary)' }}>
                <th scope="col" style={{ textAlign: 'left', padding: '6px 8px' }}>Horizon</th>
                <th scope="col" style={{ textAlign: 'right', padding: '6px 8px' }}>Cumulative ({unitLabel})</th>
              </tr>
            </thead>
            <tbody>
              {horizons.map((h) => (
                <tr key={h.horizonLabel} style={{ borderBottom: '1px solid var(--viq-border-subtle)' }}>
                  <td style={{ padding: '7px 8px' }}>{h.horizonLabel}</td>
                  <td className="viq-tabular" style={{ textAlign: 'right', padding: '7px 8px', fontWeight: 600 }}>
                    {h.value}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ position: 'relative', marginTop: 12 }}>
          <svg
            viewBox={`0 0 ${W} ${H}`}
            style={{ width: '100%', height: 'auto', display: 'block' }}
            role="img"
            aria-label={`${title} cumulative forecast chart in ${unitLabel}`}
          >
            {ticks.map((t) => {
              const y = yOf(t);
              return (
                <g key={t}>
                  <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="var(--viq-border-subtle)" strokeDasharray={t === 0 ? undefined : '3 3'} />
                  <text
                    x={padL - 8}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="11"
                    fill="var(--viq-text-muted)"
                    style={{ fontVariantNumeric: 'tabular-nums' }}
                  >
                    {t}
                  </text>
                </g>
              );
            })}

            <polyline
              fill="none"
              stroke="var(--viq-chart-forecast)"
              strokeWidth="2"
              strokeDasharray="4 3"
              points={linePts}
            />

            {horizons.map((h, i) => {
              const cx = xCenter(i);
              const barW = Math.min(54, slotW * 0.42);
              const barY = yOf(h.value);
              const barH = Math.max(2, padT + plotH - barY);
              const active = hoveredIdx === i;
              return (
                <g
                  key={h.horizonLabel}
                  tabIndex={0}
                  role="button"
                  aria-label={`${h.horizonLabel}: ${h.value} cumulative ${unitLabel}`}
                  style={{ cursor: 'pointer', outline: 'none' }}
                  onMouseEnter={() => setHoveredIdx(i)}
                  onMouseLeave={() => setHoveredIdx(null)}
                  onFocus={() => setHoveredIdx(i)}
                  onBlur={() => setHoveredIdx(null)}
                >
                  <rect
                    x={cx - barW / 2}
                    y={barY}
                    width={barW}
                    height={barH}
                    rx={6}
                    fill={active ? 'var(--viq-accent)' : 'var(--viq-chart-forecast)'}
                    fillOpacity={active ? 0.92 : 0.72}
                  />
                  <circle cx={cx} cy={barY} r={active ? 5.5 : 4} fill="var(--viq-bg-surface)" stroke="var(--viq-chart-forecast)" strokeWidth={2} />
                  <text
                    x={cx}
                    y={barY - 8}
                    textAnchor="middle"
                    fontSize="11.5"
                    fontWeight="600"
                    fill="var(--viq-text-primary)"
                    style={{ fontVariantNumeric: 'tabular-nums' }}
                  >
                    {h.value}
                  </text>
                  <text x={cx} y={H - 10} textAnchor="middle" fontSize="11.5" fill="var(--viq-text-secondary)">
                    {h.horizonLabel}
                  </text>
                </g>
              );
            })}
          </svg>
          {hoveredIdx !== null && horizons[hoveredIdx] && (
            <div
              role="status"
              style={{
                position: 'absolute',
                top: 4,
                right: 6,
                background: 'var(--viq-bg-elevated)',
                border: '1px solid var(--viq-border-strong)',
                borderRadius: 'var(--viq-radius-md)',
                padding: '5px 10px',
                fontSize: 12,
                color: 'var(--viq-text-primary)',
                boxShadow: 'var(--viq-shadow-elev)',
              }}
            >
              <strong>{horizons[hoveredIdx].horizonLabel}</strong>: {horizons[hoveredIdx].value} cumulative {unitLabel}
            </div>
          )}
        </div>
      )}
    </Surface>
  );
};
