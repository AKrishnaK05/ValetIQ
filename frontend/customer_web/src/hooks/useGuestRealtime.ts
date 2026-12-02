import { useCallback, useEffect, useRef, useState } from 'react';
import { customerApi } from '../services/customerApi';

export type GuestConnectionState = 'connected' | 'connecting' | 'reconnecting' | 'disconnected';
export type GuestFreshnessState = 'fresh' | 'stale' | 'unavailable';

interface UseGuestRealtimeOptions {
  token: string | null;
  active: boolean;
  onRefresh: () => Promise<void> | void;
  staleAfterMs?: number;
}

/**
 * Customer WebSocket synchronization via short-lived /api/customer/ws-ticket
 * with subprotocol admission ['valetiq.v1', ticket], bounded backoff, and
 * fallback REST polling only when the WebSocket is disconnected.
 */
export function useGuestRealtime({
  token,
  active,
  onRefresh,
  staleAfterMs = 20000,
}: UseGuestRealtimeOptions) {
  const [connectionState, setConnectionState] = useState<GuestConnectionState>('disconnected');
  const [freshnessState, setFreshnessState] = useState<GuestFreshnessState>('unavailable');
  const [lastSyncedAt, setLastSyncedAt] = useState<Date | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState(0);

  const onRefreshRef = useRef(onRefresh);
  onRefreshRef.current = onRefresh;

  const markSynced = useCallback(() => {
    setLastSyncedAt(new Date());
    setFreshnessState('fresh');
  }, []);

  const markUnavailable = useCallback(() => {
    setFreshnessState((prev) => (prev === 'fresh' ? 'stale' : 'unavailable'));
  }, []);

  useEffect(() => {
    if (!token || !active) {
      setConnectionState('disconnected');
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let pollTimer: number | null = null;
    let attempt = 0;
    let wasDisconnected = false;

    const startFallbackPolling = () => {
      if (pollTimer !== null) return;
      pollTimer = window.setInterval(() => {
        if (!cancelled) {
          void onRefreshRef.current();
        }
      }, 5000);
    };

    const stopFallbackPolling = () => {
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const connect = async () => {
      if (cancelled) return;
      setConnectionState(attempt === 0 ? 'connecting' : 'reconnecting');

      try {
        const wsTicket = await customerApi.createWsTicket(token);
        if (cancelled) return;

        const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
        const url = `${proto}://${window.location.host}/ws/customer`;
        ws = new WebSocket(url, [wsTicket.protocol || 'valetiq.v1', wsTicket.ticket]);

        ws.onopen = () => {
          if (cancelled) {
            ws?.close();
            return;
          }
          attempt = 0;
          setReconnectAttempt(0);
          setConnectionState('connected');
          stopFallbackPolling();
          if (wasDisconnected) {
            wasDisconnected = false;
            void onRefreshRef.current();
          }
        };

        ws.onmessage = () => {
          if (!cancelled) {
            void onRefreshRef.current();
          }
        };

        ws.onclose = (ev) => {
          if (cancelled) return;
          wasDisconnected = true;
          if (ev.code === 1008) {
            setConnectionState('disconnected');
            stopFallbackPolling();
            void onRefreshRef.current();
            return;
          }
          setConnectionState('reconnecting');
          startFallbackPolling();
          const delayMs = Math.min(30000, 1000 * Math.pow(2, attempt));
          attempt += 1;
          setReconnectAttempt(attempt);
          retryTimer = window.setTimeout(() => void connect(), delayMs);
        };

        ws.onerror = () => {
          // Handled by onclose backoff
        };
      } catch {
        if (cancelled) return;
        wasDisconnected = true;
        setConnectionState('reconnecting');
        startFallbackPolling();
        const delayMs = Math.min(30000, 1000 * Math.pow(2, attempt));
        attempt += 1;
        setReconnectAttempt(attempt);
        retryTimer = window.setTimeout(() => void connect(), delayMs);
      }
    };

    void connect();

    return () => {
      cancelled = true;
      stopFallbackPolling();
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      if (ws) {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onclose = null;
        ws.onerror = null;
        ws.close();
      }
    };
  }, [token, active]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!lastSyncedAt) return;
      if (Date.now() - lastSyncedAt.getTime() > staleAfterMs) {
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
