import React from 'react';
import {
  Badge,
  BarComparisonChart,
  EmptyState,
  ErrorState,
  KpiBand,
  PageHeader,
  Skeleton,
  Surface,
} from '../../design-system';
import type { DemandForecast, PanelState } from '../../hooks/useCommandData';
import type { HistoricalSummary } from '../../types';

export const IntelligencePage: React.FC<{
  forecast: PanelState<DemandForecast | null>;
  onRetry: () => void;
}> = ({ forecast, onRetry }) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
    <PageHeader
      title="ML Intelligence & Optimization"
      subtitle="Live demand inference paired with clearly separated synthetic benchmark baselines"
    />
    {forecast.loading ? (
      <Surface><Skeleton height={140} /></Surface>
    ) : forecast.error || !forecast.data ? (
      <ErrorState title="ML Forecast Service Unavailable" message={forecast.error || 'No response from /ml/predict/demand'} onRetry={onRetry} />
    ) : (
      <BarComparisonChart
        title="Live Operational Demand Forecast"
        subtitle={`Source: ${forecast.data.model_source} (/api/v1/ml/predict/demand)`}
        unitLabel="requests"
        items={[
          { label: 'Next 30 minutes', value: forecast.data.expected_30m, tone: 'accent' },
          { label: 'Next 60 minutes', value: forecast.data.expected_60m, tone: 'accent' },
          { label: 'Next 120 minutes', value: forecast.data.expected_120m, tone: 'ok' },
        ]}
      />
    )}

    <Surface>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <strong style={{ fontSize: 14 }}>Recorded Synthetic Evaluation Benchmarks</strong>
        <Badge tone="neutral">Synthetic Dataset · Not Live Telemetry</Badge>
      </div>
      <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
        From <code>machine_learning/evaluation/evaluation_report.json</code>:
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
        <BarComparisonChart
          title="Dispatch P95 Retrieval ETA"
          unitLabel="sec"
          items={[
            { label: 'FCFS Baseline', value: 1165.24, tone: 'baseline' },
            { label: 'Bipartite Optimized', value: 941.81, tone: 'accent' },
          ]}
        />
        <BarComparisonChart
          title="Retrieval ETA MAE"
          unitLabel="min"
          items={[
            { label: 'Facility Mean Baseline', value: 2.11, tone: 'baseline' },
            { label: 'LightGBM Predictor', value: 0.72, tone: 'ok' },
          ]}
        />
      </div>
    </Surface>
  </div>
);

export const AnalyticsPage: React.FC<{
  historical: PanelState<HistoricalSummary | null>;
  onRetry: () => void;
}> = ({ historical, onRetry }) => (
  <div>
    <PageHeader title="Business Analytics" subtitle="Observed historical operational & tipping metrics" />
    {historical.loading ? (
      <Skeleton height={110} />
    ) : historical.error || !historical.data ? (
      <ErrorState message={historical.error || 'Historical analytics unavailable'} onRetry={onRetry} />
    ) : (
      <KpiBand
        items={[
          { label: 'Completed Sessions', value: historical.data.completed_sessions, timeWindow: 'All Time' },
          { label: 'Avg Parking Duration', value: historical.data.avg_parking_minutes, unit: 'min' },
          { label: 'Avg Retrieval Time', value: historical.data.avg_retrieval_minutes, unit: 'min' },
          { label: 'Digital Valet Tips', value: `₹${historical.data.total_tips_inr}`, meta: `${historical.data.tip_count} tips` },
        ]}
      />
    )}
  </div>
);

export const DataPlatformPage: React.FC = () => (
  <div>
    <PageHeader title="Data Platform Monitoring" subtitle="Outbox relay, Kafka streaming, and Lakehouse pipeline status" />
    <EmptyState
      title="Data Platform Telemetry Endpoint Pending"
      description="This view is reserved for Phase 3+ backend integration (GET /api/v1/platform/health). Core valet operations are unaffected."
    />
  </div>
);

export const FeedbackPage: React.FC<{
  historical: PanelState<HistoricalSummary | null>;
}> = ({ historical }) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
    <PageHeader title="Customer Feedback" subtitle="Guest satisfaction summary & review explorer" />
    {historical.data && (
      <KpiBand
        items={[
          { label: 'Total Reviews', value: historical.data.review_count },
          { label: 'Average Overall Rating', value: `${historical.data.avg_overall_rating} ★`, tone: 'ok' },
        ]}
      />
    )}
    <EmptyState
      title="Individual Review Feed Pending Backend Endpoint"
      description="Aggregated review metrics above are live from /analytics/historical. Individual review rows await GET /api/v1/analytics/reviews."
    />
  </div>
);
