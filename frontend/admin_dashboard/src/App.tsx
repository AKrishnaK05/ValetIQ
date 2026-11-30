import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Building2,
  Car,
  Edit3,
  KeyRound,
  LogOut,
  MapPin,
  ParkingSquare,
  Plus,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Star,
  Users,
  XCircle,
} from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { api } from './api';
import type {
  AuthUser,
  BusinessItem,
  FacilityOccupancy,
  HistoricalSummary,
  LiveSummary,
  SpaceItem,
  ValetItem,
  ValetSessionItem,
} from './types';

type Tab = 'live' | 'facilities' | 'valets' | 'analytics';

export default function App() {
  const [auth, setAuth] = useState<AuthUser | null>(() => {
    const raw = localStorage.getItem('valetiq_auth');
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  });
  const [email, setEmail] = useState('admin@restauranta.com');
  const [password, setPassword] = useState('Admin@123');
  const [authErr, setAuthErr] = useState('');

  const [tab, setTab] = useState<Tab>('live');
  const [businesses, setBusinesses] = useState<BusinessItem[]>([]);
  const [selectedBizId, setSelectedBizId] = useState<string>('');
  const [live, setLive] = useState<LiveSummary | null>(null);
  const [historical, setHistorical] = useState<HistoricalSummary | null>(null);
  const [sessions, setSessions] = useState<ValetSessionItem[]>([]);
  const [facilities, setFacilities] = useState<FacilityOccupancy[]>([]);
  const [valets, setValets] = useState<ValetItem[]>([]);
  const [qrInfo, setQrInfo] = useState<{
    business_code?: string;
    qr_token?: string;
    qr_active?: boolean;
    qr_url: string;
  } | null>(null);
  const [showQrModal, setShowQrModal] = useState(false);
  const [forecast, setForecast] = useState<{ expected_30m: number; expected_60m: number; expected_120m: number; model_source: string } | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [toast, setToast] = useState('');

  // Admin Override modal state
  const [overrideTarget, setOverrideTarget] = useState<ValetSessionItem | null>(null);
  const [overridePin, setOverridePin] = useState('');
  const [overrideReason, setOverrideReason] = useState('');

  // New Valet Request (Admin Desk) modal state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newReg, setNewReg] = useState('');
  const [newType, setNewType] = useState('SEDAN');
  const [newModel, setNewModel] = useState('');
  const [newColor, setNewColor] = useState('');
  const [newCustName, setNewCustName] = useState('');
  const [newCustPhone, setNewCustPhone] = useState('');

  // Edit Session modal state
  const [editTarget, setEditTarget] = useState<ValetSessionItem | null>(null);
  const [editReg, setEditReg] = useState('');
  const [editModel, setEditModel] = useState('');
  const [editType, setEditType] = useState('SEDAN');
  const [editColor, setEditColor] = useState('');
  const [editCustName, setEditCustName] = useState('');
  const [editCustPhone, setEditCustPhone] = useState('');

  // Change Slot modal state
  const [slotTarget, setSlotTarget] = useState<ValetSessionItem | null>(null);
  const [availableSpaces, setAvailableSpaces] = useState<(SpaceItem & { facility_name: string })[]>([]);
  const [selectedSpaceId, setSelectedSpaceId] = useState('');
  const [slotReason, setSlotReason] = useState('');

  // Fetch Car Back modal state
  const [showFetchModal, setShowFetchModal] = useState(false);
  const [fetchSearch, setFetchSearch] = useState('');

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  const refreshAll = useCallback(async () => {
    if (!auth) return;
    try {
      const bizList = await api.getBusinesses(auth.access_token);
      setBusinesses(bizList);
      const activeBiz = selectedBizId || auth.business_id || bizList[0]?.business_id || '';
      if (activeBiz && !selectedBizId) setSelectedBizId(activeBiz);

      const [liveRes, histRes, sessRes, facRes, valRes] = await Promise.all([
        api.getLiveSummary(auth.access_token, activeBiz),
        api.getHistoricalSummary(auth.access_token, activeBiz),
        api.getSessions(auth.access_token, activeBiz),
        api.getFacilities(auth.access_token, activeBiz),
        api.getValets(auth.access_token, activeBiz),
      ]);
      setLive(liveRes);
      setHistorical(histRes);
      setSessions(sessRes);
      setFacilities(facRes);
      setValets(valRes);
      if (activeBiz) {
        const qr = await api.getBusinessQr(auth.access_token, activeBiz);
        setQrInfo(qr);
        const bizObj = bizList.find((b) => b.business_id === activeBiz);
        const now = new Date();
        const dow = now.getDay() === 0 ? 1 : now.getDay() + 1;
        const fc = await api.predictDemand(auth.access_token, {
          business_id: activeBiz,
          business_type: bizObj?.business_type || 'RESTAURANT',
          hour: now.getHours(),
          day_of_week: dow,
          is_weekend: now.getDay() === 0 || now.getDay() === 6,
        });
        setForecast(fc);
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load dashboard data');
    }
  }, [auth, selectedBizId]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    const onExpired = () => {
      setAuth(null);
      setSelectedBizId('');
    };
    window.addEventListener('valetiq:session-expired', onExpired);
    return () => window.removeEventListener('valetiq:session-expired', onExpired);
  }, []);

  // Real-time WebSocket stream for live ops updates
  useEffect(() => {
    if (!auth || !selectedBizId) return;
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/admin/${selectedBizId}?token=${auth.access_token}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = () => {
      refreshAll();
    };
    return () => ws.close();
  }, [auth, selectedBizId, refreshAll]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr('');
    try {
      const res = await api.login(email, password);
      localStorage.setItem('valetiq_auth', JSON.stringify(res));
      setAuth(res);
    } catch (err) {
      setAuthErr(err instanceof Error ? err.message : 'Login failed');
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('valetiq_auth');
    setAuth(null);
    setSelectedBizId('');
  };

  const triggerAdminRetrieve = async (sessionId: string) => {
    if (!auth) return;
    try {
      await api.adminRetrieve(auth.access_token, sessionId, 'Customer requested vehicle at admin desk');
      notify('Retrieval started & valet assigned.');
      refreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to start retrieval');
    }
  };

  const submitPinOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!auth || !overrideTarget) return;
    try {
      await api.adminOverrideHandover(auth.access_token, overrideTarget.session_id, overridePin, overrideReason);
      notify(`Emergency handover completed for ${overrideTarget.ticket_code}`);
      setOverrideTarget(null);
      setOverridePin('');
      setOverrideReason('');
      refreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Override failed');
    }
  };

  if (!auth) {
    return (
      <div className="login-wrap">
        <form className="login-card" onSubmit={handleLogin}>
          <div className="brand">
            <Car size={26} />
            <span>ValetIQ Admin</span>
          </div>
          <p style={{ color: '#94a3b8', fontSize: 14, marginBottom: 20 }}>
            Sign in to manage remote parking facilities, live valet dispatch, and operational analytics.
          </p>
          {authErr && (
            <div style={{ background: 'rgba(239,68,68,.15)', color: '#fca5a5', padding: '8px 12px', borderRadius: 8, marginBottom: 14, fontSize: 13 }}>
              {authErr}
            </div>
          )}
          <div style={{ marginBottom: 12 }}>
            <label style={{ fontSize: 12, color: '#94a3b8' }}>Email</label>
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" required />
          </div>
          <div style={{ marginBottom: 18 }}>
            <label style={{ fontSize: 12, color: '#94a3b8' }}>Password</label>
            <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" required />
          </div>
          <button className="btn primary" style={{ width: '100%', justifyContent: 'center' }} type="submit">
            Sign In
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <Car size={22} />
          <span>ValetIQ Ops</span>
        </div>

        <button className={`nav-btn ${tab === 'live' ? 'active' : ''}`} onClick={() => setTab('live')}>
          <Activity size={17} /> Live Operations
        </button>
        <button className={`nav-btn ${tab === 'facilities' ? 'active' : ''}`} onClick={() => setTab('facilities')}>
          <ParkingSquare size={17} /> Remote Facilities
        </button>
        <button className={`nav-btn ${tab === 'valets' ? 'active' : ''}`} onClick={() => setTab('valets')}>
          <Users size={17} /> Valet Workforce
        </button>
        <button className={`nav-btn ${tab === 'analytics' ? 'active' : ''}`} onClick={() => setTab('analytics')}>
          <Star size={17} /> Analytics & Config
        </button>

        <div style={{ marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
          <button className="btn" onClick={handleLogout} style={{ justifyContent: 'center' }}>
            <LogOut size={15} /> Sign Out
          </button>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <div>
            <h2 style={{ margin: 0 }}>
              {businesses.find((b) => b.business_id === selectedBizId)?.business_name || 'ValetIQ Control Center'}
            </h2>
            <span className={`badge ${wsConnected ? 'green' : 'warn'}`} style={{ marginTop: 6 }}>
              {wsConnected ? '● Live WebSocket Connected' : '○ Polling / Reconnecting'}
            </span>
          </div>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
            {businesses.length > 1 && (
              <select value={selectedBizId} onChange={(e) => setSelectedBizId(e.target.value)} style={{ width: 220 }}>
                {businesses.map((b) => (
                  <option key={b.business_id} value={b.business_id}>
                    {b.business_name}
                  </option>
                ))}
              </select>
            )}
            {qrInfo && (
              <button className="btn" onClick={() => setShowQrModal(true)}>
                <QrCode size={15} /> Entrance QR
              </button>
            )}
            <button className="btn" onClick={() => setShowFetchModal(true)}>
              <Car size={15} /> Fetch Car
            </button>
            <button className="btn primary" onClick={() => setShowCreateModal(true)}>
              <Plus size={15} /> Request Valet
            </button>
            <button className="btn" onClick={refreshAll}>
              <RefreshCw size={15} /> Refresh
            </button>
          </div>
        </div>

        {toast && (
          <div className="card" style={{ marginBottom: 16, borderColor: '#10b981', background: 'rgba(16,185,129,0.12)' }}>
            {toast}
          </div>
        )}

        <section className="kpi-grid">
          <div className="card">
            <div className="kpi-label">Vehicles Parked</div>
            <div className="kpi-value">{live?.vehicles_parked ?? 0}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Pending Collections</div>
            <div className="kpi-value">{live?.pending_collections ?? 0}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Active Retrievals</div>
            <div className="kpi-value" style={{ color: '#f59e0b' }}>{live?.active_retrievals ?? 0}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Available Valets</div>
            <div className="kpi-value" style={{ color: '#10b981' }}>{live?.available_valets ?? 0}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Parking Occupancy</div>
            <div className="kpi-value">{live?.parking_occupancy_pct ?? 0}%</div>
          </div>
        </section>

        {tab === 'live' && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Live Vehicle Lifecycle Queue</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Ticket</th>
                    <th>Vehicle</th>
                    <th>Customer</th>
                    <th>Assigned Remote Slot</th>
                    <th>Status</th>
                    <th>Admin Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr key={s.session_id}>
                      <td><strong>{s.ticket_code}</strong></td>
                      <td>
                        <div>{s.vehicle_model || 'Vehicle'}</div>
                        <small style={{ color: '#94a3b8' }}>{s.registration_number} · {s.vehicle_size}</small>
                      </td>
                      <td>
                        <div>{s.customer_name || 'Guest'}</div>
                        <small style={{ color: '#94a3b8' }}>{s.customer_phone}</small>
                      </td>
                      <td>
                        {s.parking_location ? (
                          <span>
                            {s.parking_location.facility_name} · {s.parking_location.zone} / {s.parking_location.row} / Slot {s.parking_location.slot_number}
                          </span>
                        ) : (
                          <span style={{ color: '#64748b' }}>Not assigned yet</span>
                        )}
                      </td>
                      <td>
                        <span className={`badge ${s.session_status === 'COMPLETED' ? 'green' : s.session_status.includes('RETRIEV') || s.session_status === 'READY_FOR_PICKUP' ? 'warn' : 'blue'}`}>
                          {s.session_status}
                        </span>
                      </td>
                      <td style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {!['COMPLETED', 'CANCELLED'].includes(s.session_status) && (
                          <button
                            className="btn sm"
                            onClick={() => {
                              setEditTarget(s);
                              setEditReg(s.registration_number || '');
                              setEditModel(s.vehicle_model || '');
                              setEditType(s.vehicle_type || 'SEDAN');
                              setEditColor(s.vehicle_color || '');
                              setEditCustName(s.customer_name || '');
                              setEditCustPhone(s.customer_phone?.startsWith('WEB-') ? '' : (s.customer_phone || ''));
                            }}
                          >
                            <Edit3 size={12} /> Edit
                          </button>
                        )}
                        {['PARKING_ASSIGNED', 'PARKED'].includes(s.session_status) && (
                          <button
                            className="btn sm"
                            onClick={async () => {
                              if (!auth) return;
                              setSlotTarget(s);
                              setSlotReason('');
                              try {
                                const allSpaces: (SpaceItem & { facility_name: string })[] = [];
                                for (const fac of facilities) {
                                  const sp = await api.getFacilitySpaces(auth.access_token, fac.facility_id, true);
                                  sp.forEach((item) => allSpaces.push({ ...item, facility_name: fac.facility_name }));
                                }
                                setAvailableSpaces(allSpaces);
                                setSelectedSpaceId(allSpaces[0]?.space_id || '');
                              } catch (err) {
                                notify(err instanceof Error ? err.message : 'Failed to load available slots');
                              }
                            }}
                          >
                            Change Slot
                          </button>
                        )}
                        {s.session_status === 'PARKED' && (
                          <button className="btn sm primary" onClick={() => triggerAdminRetrieve(s.session_id)}>
                            Fetch Car
                          </button>
                        )}
                        {['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING'].includes(s.session_status) && (
                          <button
                            className="btn sm"
                            onClick={async () => {
                              if (!auth) return;
                              try {
                                await api.advanceRetrievalProgress(auth.access_token, s.session_id, 'READY_FOR_PICKUP');
                                notify(`${s.ticket_code} marked Ready for Pickup.`);
                                refreshAll();
                              } catch (err) {
                                notify(err instanceof Error ? err.message : 'Failed to update stage');
                              }
                            }}
                          >
                            Mark Ready
                          </button>
                        )}
                        {['PARKED', 'RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP'].includes(s.session_status) && (
                          <button className="btn sm" onClick={() => setOverrideTarget(s)}>
                            <ShieldAlert size={13} /> PIN Handover
                          </button>
                        )}
                        {!['COMPLETED', 'CANCELLED'].includes(s.session_status) && (
                          <button
                            className="btn sm"
                            style={{ color: '#fca5a5' }}
                            onClick={async () => {
                              if (!auth) return;
                              const reason = window.prompt(`Cancel ticket ${s.ticket_code}? Reason:`, 'Customer cancelled at desk');
                              if (!reason) return;
                              try {
                                await api.cancelSession(auth.access_token, s.session_id, reason);
                                notify(`Ticket ${s.ticket_code} cancelled.`);
                                refreshAll();
                              } catch (err) {
                                notify(err instanceof Error ? err.message : 'Cancel failed');
                              }
                            }}
                          >
                            <XCircle size={12} /> Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {sessions.length === 0 && (
                    <tr>
                      <td colSpan={6} style={{ textAlign: 'center', color: '#64748b', padding: '28px 12px' }}>
                        No active valet sessions yet. Guests can scan your Entrance QR to request valet parking.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'facilities' && (
          <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))' }}>
            {facilities.map((f) => (
              <div className="card" key={f.facility_id}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h4 style={{ margin: 0 }}>{f.facility_name}</h4>
                  <span className="badge green">{f.facility_status}</span>
                </div>
                <p style={{ color: '#94a3b8', fontSize: 13 }}>
                  Distance: {f.distance_meters ?? '-'}m · Cost: ₹{f.base_hourly_cost ?? 0}/hr
                </p>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                  <span>Available: <strong>{f.available_spaces}</strong></span>
                  <span>Occupied/Reserved: <strong>{f.occupied_spaces + f.reserved_spaces}</strong> / {f.total_spaces}</span>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${Math.min(100, f.occupancy_pct)}%` }} />
                </div>
                <div style={{ marginTop: 12 }}>
                  <button
                    className="btn sm"
                    onClick={async () => {
                      if (!auth) return;
                      const zone = window.prompt('Zone name (e.g., Zone C):', 'Zone C');
                      const rowLabel = window.prompt('Row label (e.g., Row 1):', 'Row 1');
                      if (!zone || !rowLabel) return;
                      try {
                        const res = await api.bulkAddSpaces(auth.access_token, f.facility_id, {
                          zone,
                          row_label: rowLabel,
                          start_slot: 1,
                          end_slot: 5,
                          vehicle_size_compatibility: 'STANDARD',
                        });
                        notify(`Added ${res.created_count} spaces to ${f.facility_name}`);
                        refreshAll();
                      } catch (err) {
                        notify(err instanceof Error ? err.message : 'Failed to add spaces');
                      }
                    }}
                  >
                    + Add 5 Slots
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === 'valets' && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Valet Workforce & Active-Transit GPS</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Valet Name</th>
                    <th>Experience</th>
                    <th>Availability</th>
                    <th>Active Tasks</th>
                    <th>Avg Rating</th>
                    <th>Live GPS (Active Transit Only)</th>
                  </tr>
                </thead>
                <tbody>
                  {valets.map((v) => (
                    <tr key={v.valet_id}>
                      <td><strong>{v.employee_name}</strong></td>
                      <td>{v.experience_level}</td>
                      <td>
                        <span className={`badge ${v.availability_status === 'AVAILABLE' ? 'green' : 'blue'}`}>
                          {v.availability_status}
                        </span>
                      </td>
                      <td>{v.active_assignment_count}</td>
                      <td>{v.avg_rating.toFixed(2)} ★</td>
                      <td>
                        {v.gps_tracking_active ? (
                          <span className="badge green">
                            <MapPin size={12} /> {v.current_lat ? `${v.current_lat.toFixed(4)}, ${v.current_lng?.toFixed(4)}` : 'GPS Armed (Active Trip)'}
                          </span>
                        ) : (
                          <span className="badge">GPS Paused (At Rest)</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'analytics' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 16 }}>
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Historical Operations & Tipping</h3>
              <p>Completed Sessions: <strong>{historical?.completed_sessions ?? 0}</strong></p>
              <p>Avg Parking Duration: <strong>{historical?.avg_parking_minutes ?? 0} min</strong></p>
              <p>Avg Retrieval Time: <strong>{historical?.avg_retrieval_minutes ?? 0} min</strong></p>
              <p>Customer Reviews: <strong>{historical?.review_count ?? 0}</strong> (Avg: <strong>{historical?.avg_overall_rating ?? 0} ★</strong>)</p>
              <p>Digital Valet Tips: <strong>{historical?.tip_count ?? 0}</strong> (Total: <strong>₹{historical?.total_tips_inr ?? 0}</strong>)</p>
              {forecast && (
                <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--border)' }}>
                  <div style={{ fontSize: 12, color: '#10b981', fontWeight: 700 }}>ML DEMAND FORECAST ({forecast.model_source})</div>
                  <p style={{ margin: '6px 0 0' }}>
                    Next 30m: <strong>{forecast.expected_30m}</strong> · 60m: <strong>{forecast.expected_60m}</strong> · 120m: <strong>{forecast.expected_120m}</strong> requests
                  </p>
                </div>
              )}
            </div>
            <div className="card">
              <h3 style={{ marginTop: 0 }}><Building2 size={16} /> Business QR & Override PIN</h3>
              {qrInfo && (
                <div style={{ marginBottom: 14, display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
                  <div style={{ background: '#ffffff', padding: 10, borderRadius: 10, display: 'inline-block', opacity: qrInfo.qr_active === false ? 0.45 : 1 }}>
                    <QRCodeSVG id="admin-qr-svg" value={qrInfo.qr_url} size={132} bgColor="#ffffff" fgColor="#0b1120" />
                  </div>
                  <div style={{ flex: 1, minWidth: 200 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span style={{ fontSize: 12, color: '#94a3b8' }}>Customer Web App QR</span>
                      <span className={`badge ${qrInfo.qr_active === false ? 'red' : 'green'}`}>
                        {qrInfo.qr_active === false ? 'Inactive' : 'Active'}
                      </span>
                    </div>
                    <code style={{ display: 'block', padding: 8, background: '#0b1120', borderRadius: 8, marginTop: 6, fontSize: 12, wordBreak: 'break-all' }}>
                      {qrInfo.qr_url}
                    </code>
                    <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                      <button className="btn sm primary" onClick={() => setShowQrModal(true)}>
                        Standee View
                      </button>
                      <button
                        className="btn sm"
                        onClick={() => {
                          const svg = document.getElementById('admin-qr-svg');
                          if (!svg) return;
                          const xml = new XMLSerializer().serializeToString(svg);
                          const blob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' });
                          const url = URL.createObjectURL(blob);
                          const a = document.createElement('a');
                          a.href = url;
                          a.download = `valetiq-qr-${qrInfo.business_code || selectedBizId}.svg`;
                          a.click();
                          URL.revokeObjectURL(url);
                        }}
                      >
                        Download SVG
                      </button>
                      <button
                        className="btn sm"
                        onClick={async () => {
                          if (!auth || !selectedBizId) return;
                          if (!window.confirm('Regenerate QR code? Previously printed QR codes will stop working.')) return;
                          try {
                            const updated = await api.regenerateBusinessQr(auth.access_token, selectedBizId);
                            setQrInfo(updated);
                            notify('QR code regenerated.');
                          } catch (err) {
                            notify(err instanceof Error ? err.message : 'Failed to regenerate QR');
                          }
                        }}
                      >
                        Regenerate
                      </button>
                      <button
                        className="btn sm"
                        onClick={async () => {
                          if (!auth || !selectedBizId) return;
                          const nextActive = qrInfo.qr_active === false;
                          try {
                            const updated = await api.updateBusinessQrStatus(auth.access_token, selectedBizId, nextActive);
                            setQrInfo(updated);
                            notify(`QR code ${nextActive ? 'activated' : 'deactivated'}.`);
                          } catch (err) {
                            notify(err instanceof Error ? err.message : 'Failed to update QR status');
                          }
                        }}
                      >
                        {qrInfo.qr_active === false ? 'Activate' : 'Deactivate'}
                      </button>
                    </div>
                  </div>
                </div>
              )}
              <button
                className="btn"
                onClick={async () => {
                  const pin = window.prompt('Set new Business Admin Override PIN (4–12 chars):');
                  if (!pin || !auth || !selectedBizId) return;
                  try {
                    await api.setAdminPin(auth.access_token, selectedBizId, pin);
                    notify('Admin override PIN updated.');
                  } catch (err) {
                    notify(err instanceof Error ? err.message : 'Failed to update PIN');
                  }
                }}
              >
                <KeyRound size={15} /> Update Admin Override PIN
              </button>
            </div>
          </div>
        )}

        {showQrModal && qrInfo && (
          <div
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.72)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16, zIndex: 50 }}
            onClick={() => setShowQrModal(false)}
          >
            <div className="card" style={{ width: '100%', maxWidth: 380, textAlign: 'center' }} onClick={(e) => e.stopPropagation()}>
              <h3 style={{ marginTop: 0, color: '#10b981' }}>
                {businesses.find((b) => b.business_id === selectedBizId)?.business_name || 'ValetIQ Entrance QR'}
              </h3>
              <p style={{ fontSize: 13, color: '#94a3b8', marginBottom: 16 }}>
                Scan with your smartphone camera to open the ValetIQ Customer Web App — no app install or login required.
              </p>
              <div style={{ background: '#ffffff', padding: 16, borderRadius: 14, display: 'inline-block', marginBottom: 14, opacity: qrInfo.qr_active === false ? 0.45 : 1 }}>
                <QRCodeSVG id="standee-qr-svg" value={qrInfo.qr_url} size={210} bgColor="#ffffff" fgColor="#0b1120" />
              </div>
              <code style={{ display: 'block', padding: 8, background: '#0b1120', borderRadius: 8, fontSize: 12, marginBottom: 14, wordBreak: 'break-all' }}>
                {qrInfo.qr_url}
              </code>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
                <button
                  className="btn primary"
                  onClick={() => {
                    const svg = document.getElementById('standee-qr-svg');
                    if (!svg) return;
                    const xml = new XMLSerializer().serializeToString(svg);
                    const blob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `valetiq-standee-qr-${qrInfo.business_code || selectedBizId}.svg`;
                    a.click();
                    URL.revokeObjectURL(url);
                  }}
                >
                  Download QR
                </button>
                <button className="btn" onClick={() => setShowQrModal(false)}>Close</button>
              </div>
            </div>
          </div>
        )}

        {overrideTarget && (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.65)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
            <form className="card" style={{ width: '100%', maxWidth: 400 }} onSubmit={submitPinOverride}>
              <h3 style={{ marginTop: 0 }}>Admin PIN Emergency Handover</h3>
              <p style={{ fontSize: 13, color: '#94a3b8' }}>
                Ticket <strong>{overrideTarget.ticket_code}</strong> ({overrideTarget.registration_number}). All overrides are logged to the immutable audit trail.
              </p>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Admin Override PIN</label>
                <input type="password" value={overridePin} onChange={(e) => setOverridePin(e.target.value)} required placeholder="e.g. 9999" />
              </div>
              <div style={{ marginBottom: 16 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Mandatory Audit Reason</label>
                <input value={overrideReason} onChange={(e) => setOverrideReason(e.target.value)} required placeholder="Verified physical ID at desk" />
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={() => setOverrideTarget(null)}>Cancel</button>
                <button type="submit" className="btn primary">Authorize Handover</button>
              </div>
            </form>
          </div>
        )}

        {showCreateModal && (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.72)', backdropFilter: 'blur(6px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16, zIndex: 50 }} onClick={() => setShowCreateModal(false)}>
            <form
              className="card"
              style={{ width: '100%', maxWidth: 420 }}
              onClick={(e) => e.stopPropagation()}
              onSubmit={async (e) => {
                e.preventDefault();
                if (!auth || !selectedBizId) return;
                const sizeMap: Record<string, string> = { MOTORCYCLE: 'COMPACT', HATCHBACK: 'COMPACT', SUV: 'LARGE', LUXURY: 'LARGE' };
                try {
                  const created = await api.createSession(auth.access_token, {
                    business_id: selectedBizId,
                    registration_number: newReg.trim().toUpperCase(),
                    vehicle_model: newModel.trim(),
                    vehicle_type: newType,
                    vehicle_size: sizeMap[newType] || 'STANDARD',
                    vehicle_color: newColor.trim() || undefined,
                    customer_name: newCustName.trim() || undefined,
                    customer_phone: newCustPhone.trim() || undefined,
                  });
                  setShowCreateModal(false);
                  setNewReg(''); setNewModel(''); setNewColor(''); setNewCustName(''); setNewCustPhone('');
                  notify(`Created ticket ${created.ticket_code}`);
                  refreshAll();
                } catch (err) {
                  notify(err instanceof Error ? err.message : 'Failed to create request');
                }
              }}
            >
              <h3 style={{ marginTop: 0 }}>New Walk-in Valet Request</h3>
              <p style={{ fontSize: 13, color: '#94a3b8', marginTop: 0 }}>
                Create a valet ticket directly when a guest asks at the desk.
              </p>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Registration Number *</label>
                <input value={newReg} onChange={(e) => setNewReg(e.target.value.toUpperCase())} required minLength={4} placeholder="DL01AB1234" />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 12 }}>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Vehicle Type</label>
                  <select value={newType} onChange={(e) => setNewType(e.target.value)}>
                    <option value="SEDAN">Sedan</option>
                    <option value="SUV">SUV</option>
                    <option value="HATCHBACK">Hatchback</option>
                    <option value="MOTORCYCLE">Motorcycle</option>
                    <option value="LUXURY">Luxury / Van</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Colour (Optional)</label>
                  <input value={newColor} onChange={(e) => setNewColor(e.target.value)} placeholder="White" />
                </div>
              </div>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Vehicle Model *</label>
                <input value={newModel} onChange={(e) => setNewModel(e.target.value)} required minLength={2} placeholder="Honda City" />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 16 }}>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Guest Name</label>
                  <input value={newCustName} onChange={(e) => setNewCustName(e.target.value)} placeholder="Optional" />
                </div>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Phone</label>
                  <input value={newCustPhone} onChange={(e) => setNewCustPhone(e.target.value)} placeholder="Optional" />
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={() => setShowCreateModal(false)}>Cancel</button>
                <button type="submit" className="btn primary">Create Ticket</button>
              </div>
            </form>
          </div>
        )}

        {editTarget && (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.72)', backdropFilter: 'blur(6px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16, zIndex: 50 }} onClick={() => setEditTarget(null)}>
            <form
              className="card"
              style={{ width: '100%', maxWidth: 420 }}
              onClick={(e) => e.stopPropagation()}
              onSubmit={async (e) => {
                e.preventDefault();
                if (!auth) return;
                try {
                  await api.updateSession(auth.access_token, editTarget.session_id, {
                    registration_number: editReg.trim().toUpperCase(),
                    vehicle_model: editModel.trim(),
                    vehicle_type: editType,
                    vehicle_color: editColor.trim(),
                    customer_name: editCustName.trim(),
                    customer_phone: editCustPhone.trim() || undefined,
                  });
                  setEditTarget(null);
                  notify(`Updated ticket ${editTarget.ticket_code}`);
                  refreshAll();
                } catch (err) {
                  notify(err instanceof Error ? err.message : 'Update failed');
                }
              }}
            >
              <h3 style={{ marginTop: 0 }}>Edit Ticket {editTarget.ticket_code}</h3>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Registration Number</label>
                <input value={editReg} onChange={(e) => setEditReg(e.target.value.toUpperCase())} required minLength={4} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 12 }}>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Vehicle Type</label>
                  <select value={editType} onChange={(e) => setEditType(e.target.value)}>
                    <option value="SEDAN">Sedan</option>
                    <option value="SUV">SUV</option>
                    <option value="HATCHBACK">Hatchback</option>
                    <option value="MOTORCYCLE">Motorcycle</option>
                    <option value="LUXURY">Luxury / Van</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Colour</label>
                  <input value={editColor} onChange={(e) => setEditColor(e.target.value)} />
                </div>
              </div>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Vehicle Model</label>
                <input value={editModel} onChange={(e) => setEditModel(e.target.value)} required minLength={2} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 16 }}>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Guest Name</label>
                  <input value={editCustName} onChange={(e) => setEditCustName(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 12, color: '#94a3b8' }}>Phone</label>
                  <input value={editCustPhone} onChange={(e) => setEditCustPhone(e.target.value)} />
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={() => setEditTarget(null)}>Cancel</button>
                <button type="submit" className="btn primary">Save Changes</button>
              </div>
            </form>
          </div>
        )}

        {slotTarget && (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.72)', backdropFilter: 'blur(6px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16, zIndex: 50 }} onClick={() => setSlotTarget(null)}>
            <form
              className="card"
              style={{ width: '100%', maxWidth: 420 }}
              onClick={(e) => e.stopPropagation()}
              onSubmit={async (e) => {
                e.preventDefault();
                if (!auth || !selectedSpaceId) return;
                try {
                  await api.overrideSlot(auth.access_token, slotTarget.session_id, selectedSpaceId, slotReason || 'Admin slot reassignment');
                  setSlotTarget(null);
                  notify(`Reassigned slot for ${slotTarget.ticket_code}`);
                  refreshAll();
                } catch (err) {
                  notify(err instanceof Error ? err.message : 'Slot override failed');
                }
              }}
            >
              <h3 style={{ marginTop: 0 }}>Change Parking Slot ({slotTarget.ticket_code})</h3>
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Available Slot</label>
                <select value={selectedSpaceId} onChange={(e) => setSelectedSpaceId(e.target.value)} required>
                  {availableSpaces.map((sp) => (
                    <option key={sp.space_id} value={sp.space_id}>
                      {sp.facility_name} — {sp.zone} / {sp.row_label} / Slot {sp.slot_number} ({sp.vehicle_size_compatibility})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ marginBottom: 16 }}>
                <label style={{ fontSize: 12, color: '#94a3b8' }}>Reason</label>
                <input value={slotReason} onChange={(e) => setSlotReason(e.target.value)} required minLength={3} placeholder="Moved to closer bay" />
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={() => setSlotTarget(null)}>Cancel</button>
                <button type="submit" className="btn primary" disabled={!selectedSpaceId}>Update Slot</button>
              </div>
            </form>
          </div>
        )}

        {showFetchModal && (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.72)', backdropFilter: 'blur(6px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16, zIndex: 50 }} onClick={() => setShowFetchModal(false)}>
            <div className="card" style={{ width: '100%', maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
              <h3 style={{ marginTop: 0 }}>Fetch Parked Vehicle</h3>
              <p style={{ fontSize: 13, color: '#94a3b8', marginTop: 0 }}>
                Search by ticket number, plate, or guest name to request retrieval immediately.
              </p>
              <input
                value={fetchSearch}
                onChange={(e) => setFetchSearch(e.target.value)}
                placeholder="Search ticket (VIQ-...), plate, or guest..."
                style={{ marginBottom: 14 }}
              />
              <div style={{ maxHeight: 280, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
                {sessions
                  .filter((s) => s.session_status === 'PARKED')
                  .filter((s) => {
                    const q = fetchSearch.trim().toLowerCase();
                    if (!q) return true;
                    return (
                      s.ticket_code.toLowerCase().includes(q) ||
                      (s.registration_number || '').toLowerCase().includes(q) ||
                      (s.customer_name || '').toLowerCase().includes(q)
                    );
                  })
                  .map((s) => (
                    <div
                      key={s.session_id}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 10,
                        padding: '10px 12px',
                        borderRadius: 10,
                        background: 'var(--panel-alt)',
                        border: '1px solid var(--border)',
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 700, fontSize: 13.5 }}>
                          {s.ticket_code} · {s.registration_number}
                        </div>
                        <div style={{ fontSize: 12, color: '#94a3b8' }}>
                          {s.vehicle_model} {s.customer_name ? `· ${s.customer_name}` : ''}
                        </div>
                      </div>
                      <button
                        className="btn sm primary"
                        onClick={async () => {
                          await triggerAdminRetrieve(s.session_id);
                          setShowFetchModal(false);
                          setFetchSearch('');
                        }}
                      >
                        Fetch Car
                      </button>
                    </div>
                  ))}
                {sessions.filter((s) => s.session_status === 'PARKED').length === 0 && (
                  <div style={{ textAlign: 'center', color: '#64748b', padding: 20, fontSize: 13 }}>
                    No parked vehicles currently available for retrieval.
                  </div>
                )}
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 14 }}>
                <button type="button" className="btn" onClick={() => setShowFetchModal(false)}>Close</button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
