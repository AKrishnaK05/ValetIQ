import React, { useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  Bell,
  BrainCircuit,
  Car,
  Database,
  LayoutDashboard,
  List,
  LogOut,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  ParkingSquare,
  Plus,
  QrCode,
  RefreshCw,
  Search,
  Sliders,
  UserCog,
  Users,
  Zap,
  type LucideIcon,
} from 'lucide-react';
import {
  Badge,
  BrandLockup,
  BrandMark,
  Breadcrumb,
  Button,
  ConnectivityBanner,
  DataFreshnessIndicator,
  Dialog,
  DropdownMenu,
  IconButton,
  SearchInput,
  Select,
  ThemeSwitcher,
  ToastRegion,
} from '../design-system';
import { COMMAND_ROUTES, isRouteVisibleForRole, type RouteId } from '../routes';
import type { ConnectionState, FreshnessState } from '../hooks/useRealtimeSync';
import type { AuthUser, BusinessItem, ValetSessionItem } from '../types';

const ROUTE_ICONS: Record<RouteId, LucideIcon> = {
  overview: LayoutDashboard,
  live: Zap,
  sessions: List,
  facilities: ParkingSquare,
  workforce: Users,
  intelligence: BrainCircuit,
  analytics: BarChart3,
  'data-platform': Database,
  feedback: MessageSquareText,
  'qr-settings': QrCode,
  'venue-settings': Sliders,
  account: UserCog,
};

interface CommandShellProps {
  auth: AuthUser;
  activeRoute: RouteId;
  onNavigate: (route: RouteId) => void;
  businesses: BusinessItem[];
  selectedBizId: string;
  onSelectBusiness: (id: string) => void;
  sessions: ValetSessionItem[];
  onInspectSession: (session: ValetSessionItem) => void;
  connectionState: ConnectionState;
  freshnessState: FreshnessState;
  lastSyncedAt: Date | null;
  reconnectAttempt?: number;
  onRefresh: () => void;
  onOpenWalkIn: () => void;
  onOpenFetchCar: () => void;
  onLogout: () => void;
  exceptionCount: number;
  toast: string | null;
  children: React.ReactNode;
}

export const CommandShell: React.FC<CommandShellProps> = ({
  auth,
  activeRoute,
  onNavigate,
  businesses,
  selectedBizId,
  onSelectBusiness,
  sessions,
  onInspectSession,
  connectionState,
  freshnessState,
  lastSyncedAt,
  reconnectAttempt = 0,
  onRefresh,
  onOpenWalkIn,
  onOpenFetchCar,
  onLogout,
  exceptionCount,
  toast,
  children,
}) => {
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('valetiq_sidebar_collapsed') === '1';
    } catch {
      return false;
    }
  });
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem('valetiq_sidebar_collapsed', next ? '1' : '0');
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const visibleRoutes = useMemo(
    () => COMMAND_ROUTES.filter((r) => isRouteVisibleForRole(r, auth.role)),
    [auth.role]
  );

  const activeMeta = visibleRoutes.find((r) => r.id === activeRoute) || visibleRoutes[0];
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent);
  const shortcutLabel = isMac ? '⌘K' : 'Ctrl+K';

  const syncedLabel =
    freshnessState === 'unavailable'
      ? 'Not synced yet'
      : lastSyncedAt
      ? `${Math.max(0, Math.round((Date.now() - lastSyncedAt.getTime()) / 1000))}s ago`
      : 'Syncing';

  const searchResults = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return sessions.slice(0, 6);
    return sessions
      .filter(
        (s) =>
          s.ticket_code.toLowerCase().includes(q) ||
          (s.registration_number || '').toLowerCase().includes(q) ||
          (s.customer_name || '').toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [sessions, searchQuery]);

  const groups: ('Operations' | 'Intelligence' | 'Administration')[] = [
    'Operations',
    'Intelligence',
    'Administration',
  ];

  return (
    <div
      className={`viq-command-shell ${collapsed ? 'is-collapsed' : ''}`}
      style={{
        minHeight: '100vh',
        background: 'var(--viq-bg-canvas)',
        color: 'var(--viq-text-primary)',
        fontFamily: 'var(--viq-font-sans)',
      }}
    >
      {/* Desktop Sidebar */}
      <aside className="viq-sidebar" aria-label="Primary Navigation">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '2px 4px 14px' }}>
          {collapsed ? <BrandMark variant="command" size={26} /> : <BrandLockup product="Command" variant="command" size={26} />}
          <IconButton
            label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            size="sm"
            variant="ghost"
            onClick={toggleCollapsed}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </IconButton>
        </div>

        {!collapsed && businesses.length > 0 && (
          <div style={{ marginBottom: 14 }}>
            <Select
              label="Active Venue"
              aria-label="Active Venue"
              value={selectedBizId}
              onChange={(e) => onSelectBusiness(e.target.value)}
              options={businesses.map((b) => ({ value: b.business_id, label: b.business_name }))}
            />
          </div>
        )}

        {groups.map((grp) => {
          const items = visibleRoutes.filter((r) => r.group === grp);
          if (items.length === 0) return null;
          return (
            <div key={grp} style={{ marginTop: 12 }}>
              {!collapsed && (
                <div
                  style={{
                    fontSize: 11,
                    fontWeight: 600,
                    textTransform: 'uppercase',
                    letterSpacing: '0.06em',
                    color: 'var(--viq-text-muted)',
                    padding: '4px 10px 6px',
                  }}
                >
                  {grp}
                </div>
              )}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                {items.map((route) => {
                  const Icon = ROUTE_ICONS[route.id];
                  const active = route.id === activeRoute;
                  return (
                    <button
                      key={route.id}
                      type="button"
                      aria-label={route.label}
                      aria-current={active ? 'page' : undefined}
                      onClick={() => onNavigate(route.id)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: collapsed ? 'center' : 'space-between',
                        gap: 8,
                        width: '100%',
                        padding: '8px 10px',
                        borderRadius: 'var(--viq-radius-md)',
                        border: 'none',
                        boxShadow: active && !collapsed ? 'inset 2px 0 0 var(--viq-accent)' : undefined,
                        background: active ? 'var(--viq-accent-soft)' : 'transparent',
                        color: active ? 'var(--viq-accent-text)' : 'var(--viq-text-secondary)',
                        fontFamily: 'var(--viq-font-sans)',
                        fontSize: 13.5,
                        lineHeight: 1.35,
                        fontWeight: active ? 600 : 500,
                        cursor: 'pointer',
                      }}
                    >
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                        <Icon size={16} />
                        {!collapsed && <span>{route.label}</span>}
                      </span>
                      {!collapsed && route.id === 'overview' && exceptionCount > 0 && (
                        <Badge tone="warn">{exceptionCount}</Badge>
                      )}
                      {!collapsed && route.deferred && <Badge tone="neutral">Future</Badge>}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}

        <div style={{ marginTop: 'auto', paddingTop: 12, borderTop: '1px solid var(--viq-border-subtle)' }}>
          <Button
            variant="ghost"
            size="sm"
            onClick={onLogout}
            aria-label="Sign out"
            style={{ width: '100%', justifyContent: collapsed ? 'center' : 'flex-start', padding: '8px 10px' }}
          >
            <LogOut size={14} />
            {!collapsed && <span>Sign Out</span>}
          </Button>
        </div>
      </aside>

      {/* Main Workspace */}
      <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
        <header
          style={{
            minHeight: 54,
            background: 'var(--viq-bg-surface)',
            borderBottom: '1px solid var(--viq-border-subtle)',
            padding: '8px 24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <Breadcrumb items={[activeMeta.group, activeMeta.label]} />
            <DataFreshnessIndicator
              connected={connectionState === 'connected'}
              freshness={freshnessState}
              lastSyncedLabel={syncedLabel}
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            <Button size="sm" variant="ghost" onClick={() => setSearchOpen(true)} aria-label="Global search">
              <Search size={13} />
              <span>{shortcutLabel}</span>
            </Button>
            <Button size="sm" variant="secondary" onClick={onOpenFetchCar}>
              <Car size={13} />
              <span>Fetch Car</span>
            </Button>
            <Button size="sm" variant="primary" onClick={onOpenWalkIn}>
              <Plus size={13} />
              <span>Request Valet</span>
            </Button>
            <IconButton label="Refresh operational data" size="sm" variant="ghost" onClick={onRefresh}>
              <RefreshCw size={14} />
            </IconButton>
            <IconButton label="View exceptions" size="sm" variant="ghost" onClick={() => onNavigate('overview')}>
              <Bell size={14} />
            </IconButton>
            <ThemeSwitcher compact />
            <DropdownMenu
              label={auth.role.replace('_', ' ')}
              items={[
                { id: 'acct', label: 'Account & Security', onSelect: () => onNavigate('account') },
                { id: 'logout', label: 'Sign Out', onSelect: onLogout },
              ]}
            />
          </div>
        </header>

        <main className="viq-main-content">
          {connectionState !== 'connected' && (
            <div style={{ marginBottom: 14 }}>
              <ConnectivityBanner
                connected={false}
                staleLabel={`WebSocket ${connectionState}${reconnectAttempt > 0 ? ` (attempt ${reconnectAttempt})` : ''} · REST data ${freshnessState}${lastSyncedAt ? ` (${syncedLabel})` : ''}`}
                onRetry={onRefresh}
              />
            </div>
          )}
          {toast && (
            <div style={{ marginBottom: 14 }}>
              <ToastRegion message={toast} />
            </div>
          )}
          {children}
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="viq-mobile-nav" aria-label="Mobile Navigation">
        {(['overview', 'live', 'facilities', 'qr-settings'] as RouteId[])
          .filter((id) => visibleRoutes.some((r) => r.id === id))
          .map((id) => {
            const meta = visibleRoutes.find((r) => r.id === id)!;
            const Icon = ROUTE_ICONS[id];
            const active = activeRoute === id;
            return (
              <button
                key={id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => onNavigate(id)}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: 2,
                  border: 'none',
                  background: 'transparent',
                  color: active ? 'var(--viq-accent-text)' : 'var(--viq-text-secondary)',
                  fontSize: 11,
                  fontWeight: active ? 700 : 500,
                  cursor: 'pointer',
                  padding: '4px 8px',
                }}
              >
                <Icon size={16} />
                <span>{meta.label.split(' ')[0]}</span>
              </button>
            );
          })}
      </nav>

      {/* Global Search Dialog */}
      <Dialog
        open={searchOpen}
        onOpenChange={setSearchOpen}
        title="Search Sessions & Pages"
        description="Jump directly to a valet ticket, registration plate, or Command view."
      >
        <SearchInput
          value={searchQuery}
          onChange={setSearchQuery}
          placeholder="Ticket (VIQ-...), plate, or guest..."
        />
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 12, maxHeight: 260, overflowY: 'auto' }}>
          {searchResults.map((s) => (
            <Button
              key={s.session_id}
              variant="secondary"
              style={{ justifyContent: 'space-between', width: '100%' }}
              onClick={() => {
                setSearchOpen(false);
                onInspectSession(s);
              }}
            >
              <span className="viq-tabular">
                <strong>{s.ticket_code}</strong> · {s.registration_number || 'Pending'}
              </span>
              <Badge tone="neutral">{s.session_status}</Badge>
            </Button>
          ))}
          {searchResults.length === 0 && (
            <div style={{ fontSize: 12.5, color: 'var(--viq-text-muted)', padding: 10 }}>
              No matching vehicle sessions found.
            </div>
          )}
        </div>
      </Dialog>
    </div>
  );
};
