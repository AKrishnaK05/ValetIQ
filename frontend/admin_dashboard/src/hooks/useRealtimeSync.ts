import { useCallback, useEffect, useRef, useState } from 'react';

export type ConnectionState = 'connected' | 'connecting' | 'reconnecting' | 'disconnected';
export type FreshnessState = 'fresh' | 'stale' | 'unavailable';

interface UseRealtimeSyncOptions {
  token: string | null;
  businessId: string;
  onSyncTrigger: () => Promise<void> | void;
  staleAfterMs?: number;
}

/**
 * Resilient WebSocket synchronization adapter with bounded exponential backoff,
 * clean unmount/tenant-switch teardown, and separate connection vs freshness state.
 */
export function useRealtimeSync({
  token,
  businessId,
  onSyncTrigger,
  staleAfterMs = 20000,
}: UseRealtimeSyncOptions) {
  const [connectionState, setConnectionState] = useState<ConnectionState>('disconnected');
  const [lastSyncedAt, setLastSyncedAt] = useState<Date | null>(null);
  const [freshnessState, setFreshnessState] = useState<FreshnessState>('unavailable');
  const [reconnectAttempt, setReconnectAttempt] = useState(0);
  const onSyncRef = useRef(onSyncTrigger);
  onSyncRef.current = onSyncTrigger;

  const markSynced = useCallback(() => {
    setLastSyncedAt(new Date());
    setFreshnessState('fresh');
  }, []);

  const markUnavailable = useCallback(() => {
    setFreshnessState((prev) => (prev === 'fresh' ? 'stale' : 'unavailable'));
  }, []);

  useEffect(() => {
    if (!token || !businessId) {
      setConnectionState('disconnected');
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let attempt = 0;
    let wasDisconnected = false;

    const connect = () => {
      if (cancelled) return;
      setConnectionState(attempt === 0 ? 'connecting' : 'reconnecting');

      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const url = `${proto}://${window.location.host}/ws/admin/${encodeURIComponent(businessId)}?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (cancelled) {
          ws?.close();
          return;
        }
        attempt = 0;
        setReconnectAttempt(0);
        setConnectionState('connected');
        if (wasDisconnected) {
          wasDisconnected = false;
          void onSyncRef.current();
        }
      };

      ws.onmessage = () => {
        if (!cancelled) {
          void onSyncRef.current();
        }
      };

      ws.onclose = () => {
        if (cancelled) return;
        wasDisconnected = true;
        setConnectionState('reconnecting');
        const delayMs = Math.min(30000, 1000 * Math.pow(2, attempt));
        attempt += 1;
        setReconnectAttempt(attempt);
        retryTimer = window.setTimeout(connect, delayMs);
      };

      ws.onerror = () => {
        // Closed handler performs bounded backoff reconnection
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      if (ws) {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onclose = null;
        ws.onerror = null;
        ws.close();
      }
    };
  }, [token, businessId]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!lastSyncedAt) return;
      const age = Date.now() - lastSyncedAt.getTime();
      if (age > staleAfterMs) {
        setFreshnessState('stale');
      }
    }, 5000);
    return () => window.clearInterval(timer);
  }, [lastSyncedAt, staleAfterMs]);

  return {
    connectionState,
    freshnessState,
    lastSyncedAt,
    reconnectAttempt,
    markSynced,
    markUnavailable,
  };
}
