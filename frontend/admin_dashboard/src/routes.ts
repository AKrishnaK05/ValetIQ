import type { AuthUser } from './types';

export type RouteId =
  | 'overview'
  | 'live'
  | 'sessions'
  | 'facilities'
  | 'workforce'
  | 'intelligence'
  | 'analytics'
  | 'data-platform'
  | 'feedback'
  | 'qr-settings'
  | 'venue-settings'
  | 'account';

export interface RouteMeta {
  id: RouteId;
  label: string;
  group: 'Operations' | 'Intelligence' | 'Administration';
  roles?: AuthUser['role'][];
  deferred?: boolean;
}

export const COMMAND_ROUTES: RouteMeta[] = [
  { id: 'overview', label: 'Overview', group: 'Operations' },
  { id: 'live', label: 'Live Operations', group: 'Operations' },
  { id: 'sessions', label: 'Vehicle Sessions', group: 'Operations' },
  { id: 'facilities', label: 'Parking Facilities', group: 'Operations' },
  { id: 'workforce', label: 'Workforce', group: 'Operations', roles: ['SUPER_ADMIN', 'BUSINESS_ADMIN'] },
  { id: 'intelligence', label: 'Intelligence', group: 'Intelligence' },
  { id: 'analytics', label: 'Business Analytics', group: 'Intelligence', roles: ['SUPER_ADMIN', 'BUSINESS_ADMIN'] },
  { id: 'data-platform', label: 'Data Platform', group: 'Intelligence', roles: ['SUPER_ADMIN'] },
  { id: 'feedback', label: 'Customer Feedback', group: 'Intelligence', roles: ['SUPER_ADMIN', 'BUSINESS_ADMIN'] },
  { id: 'qr-settings', label: 'QR Management', group: 'Administration', roles: ['SUPER_ADMIN', 'BUSINESS_ADMIN'] },
  { id: 'venue-settings', label: 'Venue Settings', group: 'Administration', roles: ['SUPER_ADMIN', 'BUSINESS_ADMIN'] },
  { id: 'account', label: 'Account & Security', group: 'Administration' },
];

export function isRouteVisibleForRole(route: RouteMeta, role: AuthUser['role']): boolean {
  if (!route.roles) return true;
  return route.roles.includes(role);
}
