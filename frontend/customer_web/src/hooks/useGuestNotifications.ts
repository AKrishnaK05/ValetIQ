import { useCallback, useEffect, useState } from 'react';

export type NotificationPermissionState = 'granted' | 'denied' | 'default' | 'unsupported';

function readPermission(): NotificationPermissionState {
  if (typeof window === 'undefined' || typeof Notification === 'undefined') {
    return 'unsupported';
  }
  return Notification.permission as NotificationPermissionState;
}

/**
 * Browser notification helper for Guest status transitions.
 * Requests permission only on explicit user action and never places
 * sensitive credentials or OTP codes in notification bodies.
 */
export function useGuestNotifications(sessionStatus?: string, ticketCode?: string) {
  const [permission, setPermission] = useState<NotificationPermissionState>(readPermission);
  const [lastNotifiedStatus, setLastNotifiedStatus] = useState<string | null>(null);

  const requestPermission = useCallback(async () => {
    if (typeof Notification === 'undefined') {
      setPermission('unsupported');
      return;
    }
    if (Notification.permission === 'denied') {
      setPermission('denied');
      return;
    }
    const result = await Notification.requestPermission();
    setPermission(result as NotificationPermissionState);
  }, []);

  useEffect(() => {
    if (!sessionStatus || !ticketCode) return;
    if (permission !== 'granted' || typeof Notification === 'undefined') return;
    if (lastNotifiedStatus === sessionStatus) return;

    if (sessionStatus === 'PARKED') {
      setLastNotifiedStatus(sessionStatus);
      new Notification('Vehicle Safely Parked — ValetIQ', {
        body: `Valet pass ${ticketCode} is parked. Request retrieval anytime.`,
      });
    } else if (sessionStatus === 'READY_FOR_PICKUP') {
      setLastNotifiedStatus(sessionStatus);
      new Notification('Vehicle Ready for Pickup — ValetIQ', {
        body: `Your vehicle for pass ${ticketCode} is at the pickup desk.`,
      });
    }
  }, [sessionStatus, ticketCode, permission, lastNotifiedStatus]);

  return { permission, requestPermission };
}
