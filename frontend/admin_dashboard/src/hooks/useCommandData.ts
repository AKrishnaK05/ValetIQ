import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type {
  AuthUser,
  BusinessItem,
  FacilityOccupancy,
  HistoricalSummary,
  LiveSummary,
  ValetItem,
  ValetSessionItem,
} from '../types';

export interface QrInfo {
  business_id: string;
  business_code: string;
  business_name: string;
  qr_token: string;
  qr_active: boolean;
  qr_url: string;
}

export interface DemandForecast {
  status?: 'available' | 'unavailable';
  expected_30m: number | null;
  expected_60m: number | null;
  expected_120m: number | null;
  model_source: string;
  model_version?: string | null;
  feature_schema_version?: string | null;
  feature_as_of?: string | null;
  predicted_at?: string | null;
  reason?: string | null;
}

export interface PanelState<T> {
  data: T;
  loading: boolean;
  error: string | null;
}

/**
 * Tenant-scoped data synchronization hook.
 * Clears previous tenant data immediately when selectedBizId changes and
 * discards stale out-of-order responses using a monotonic request sequence ID.
 */
export function useCommandData(
  auth: AuthUser | null,
  selectedBizId: string,
  setSelectedBizId: (id: string) => void,
  onSyncSuccess?: () => void,
  onSyncFailure?: () => void
) {
  const [businesses, setBusinesses] = useState<BusinessItem[]>([]);
  const [live, setLive] = useState<PanelState<LiveSummary | null>>({ data: null, loading: false, error: null });
  const [historical, setHistorical] = useState<PanelState<HistoricalSummary | null>>({ data: null, loading: false, error: null });
  const [sessions, setSessions] = useState<PanelState<ValetSessionItem[]>>({ data: [], loading: false, error: null });
  const [facilities, setFacilities] = useState<PanelState<FacilityOccupancy[]>>({ data: [], loading: false, error: null });
  const [valets, setValets] = useState<PanelState<ValetItem[]>>({ data: [], loading: false, error: null });
  const [qrInfo, setQrInfo] = useState<PanelState<QrInfo | null>>({ data: null, loading: false, error: null });
  const [forecast, setForecast] = useState<PanelState<DemandForecast | null>>({ data: null, loading: false, error: null });

  const reqSeqRef = useRef(0);
  const lastBizRef = useRef<string>('');
  const setSelectedBizRef = useRef(setSelectedBizId);
  setSelectedBizRef.current = setSelectedBizId;
  const onSyncSuccessRef = useRef(onSyncSuccess);
  onSyncSuccessRef.current = onSyncSuccess;
  const onSyncFailureRef = useRef(onSyncFailure);
  onSyncFailureRef.current = onSyncFailure;

  const refreshAll = useCallback(async () => {
    if (!auth) return;
    const seq = ++reqSeqRef.current;

    // Reset tenant-scoped state immediately on tenant switch to prevent cross-tenant flash
    if (lastBizRef.current !== selectedBizId) {
      lastBizRef.current = selectedBizId;
      setLive({ data: null, loading: true, error: null });
      setHistorical({ data: null, loading: true, error: null });
      setSessions({ data: [], loading: true, error: null });
      setFacilities({ data: [], loading: true, error: null });
      setValets({ data: [], loading: true, error: null });
      setQrInfo({ data: null, loading: true, error: null });
      setForecast({ data: null, loading: true, error: null });
    }

    try {
      const bizList = await api.getBusinesses(auth.access_token);
      if (seq !== reqSeqRef.current) return;
      setBusinesses(bizList);

      const activeBiz = selectedBizId || auth.business_id || bizList[0]?.business_id || '';
      if (activeBiz && !selectedBizId) {
        setSelectedBizRef.current(activeBiz);
        return;
      }
      if (!activeBiz) return;

      const isAdmin = auth.role === 'SUPER_ADMIN' || auth.role === 'BUSINESS_ADMIN';
      const now = new Date();
      const dow = now.getDay() === 0 ? 1 : now.getDay() + 1;
      const bizObj = bizList.find((b) => b.business_id === activeBiz);

      const results = await Promise.allSettled([
        isAdmin ? api.getLiveSummary(auth.access_token, activeBiz) : Promise.resolve(null),
        isAdmin ? api.getHistoricalSummary(auth.access_token, activeBiz) : Promise.resolve(null),
        api.getSessions(auth.access_token, activeBiz),
        api.getFacilities(auth.access_token, activeBiz),
        isAdmin ? api.getValets(auth.access_token, activeBiz) : Promise.resolve([]),
        api.getBusinessQr(auth.access_token, activeBiz),
        api.predictDemand(auth.access_token, {
          business_id: activeBiz,
          business_type: bizObj?.business_type || 'RESTAURANT',
          hour: now.getHours(),
          day_of_week: dow,
          is_weekend: now.getDay() === 0 || now.getDay() === 6,
        }),
      ]);

      if (seq !== reqSeqRef.current) return;

      const [rLive, rHist, rSess, rFac, rVal, rQr, rFc] = results;
      setLive(
        rLive.status === 'fulfilled'
          ? { data: rLive.value, loading: false, error: null }
          : { data: null, loading: false, error: rLive.reason?.message || 'Failed to load live summary' }
      );
      setHistorical(
        rHist.status === 'fulfilled'
          ? { data: rHist.value, loading: false, error: null }
          : { data: null, loading: false, error: rHist.reason?.message || 'Failed to load historical analytics' }
      );
      setSessions(
        rSess.status === 'fulfilled'
          ? { data: rSess.value, loading: false, error: null }
          : { data: [], loading: false, error: rSess.reason?.message || 'Failed to load sessions' }
      );
      setFacilities(
        rFac.status === 'fulfilled'
          ? { data: rFac.value, loading: false, error: null }
          : { data: [], loading: false, error: rFac.reason?.message || 'Failed to load facilities' }
      );
      setValets(
        rVal.status === 'fulfilled'
          ? { data: rVal.value, loading: false, error: null }
          : { data: [], loading: false, error: rVal.reason?.message || 'Failed to load valets' }
      );
      setQrInfo(
        rQr.status === 'fulfilled'
          ? { data: rQr.value, loading: false, error: null }
          : { data: null, loading: false, error: rQr.reason?.message || 'Failed to load QR info' }
      );
      setForecast(
        rFc.status === 'fulfilled'
          ? { data: rFc.value, loading: false, error: null }
          : { data: null, loading: false, error: rFc.reason?.message || 'Demand forecast unavailable' }
      );

      if (results.some((r) => r.status === 'fulfilled')) {
        onSyncSuccessRef.current?.();
      } else {
        onSyncFailureRef.current?.();
      }
    } catch {
      if (seq !== reqSeqRef.current) return;
      onSyncFailureRef.current?.();
    }
  }, [auth, selectedBizId]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  return {
    businesses,
    live,
    historical,
    sessions,
    facilities,
    valets,
    qrInfo,
    setQrInfo,
    forecast,
    refreshAll,
  };
}
