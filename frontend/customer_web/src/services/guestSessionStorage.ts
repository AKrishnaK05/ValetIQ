const SESSION_KEY = 'valetiq_guest_session_v1';

export interface StoredGuestSession {
  token: string;
  businessIdentifier: string | null;
}

/**
 * Narrowly scoped sessionStorage persistence for customer bearer credentials.
 * Never writes tokens to localStorage, URLs, or logs.
 */
export function readGuestSession(): StoredGuestSession | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredGuestSession;
    return parsed?.token ? parsed : null;
  } catch {
    return null;
  }
}

export function writeGuestSession(session: StoredGuestSession): void {
  try {
    window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export function clearGuestSession(): void {
  try {
    window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // Ignore storage errors
  }
}
