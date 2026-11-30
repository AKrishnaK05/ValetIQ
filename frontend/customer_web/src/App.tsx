import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Bell,
  Car,
  Check,
  CheckCircle2,
  Clock,
  KeyRound,
  MapPin,
  ShieldCheck,
  Sparkles,
  Star,
  UserCheck,
} from 'lucide-react';
import { customerApi } from './api';
import type { CustomerBusinessInfo, CustomerTicket } from './types';

const TOKEN_STORAGE_KEY = 'valetiq_customer_token';

type ViewMode =
  | 'loading'
  | 'invalid_qr'
  | 'landing'
  | 'vehicle_form'
  | 'confirmation'
  | 'ticket'
  | 'thank_you';

const VEHICLE_TYPES = [
  { id: 'SEDAN', label: 'Sedan' },
  { id: 'SUV', label: 'SUV' },
  { id: 'HATCHBACK', label: 'Hatchback' },
  { id: 'MOTORCYCLE', label: 'Motorcycle' },
  { id: 'LUXURY', label: 'Luxury / Van' },
];

const PARKING_STEPS = [
  { key: 'REQUESTED', label: 'Request received' },
  { key: 'COLLECTION_ASSIGNED', label: 'Valet assigned' },
  { key: 'RECEIVED', label: 'Vehicle collected' },
  { key: 'PARKING_ASSIGNED', label: 'Parking in progress' },
  { key: 'PARKED', label: 'Vehicle parked' },
];

const RETRIEVAL_STEPS = [
  { key: 'RETRIEVAL_REQUESTED', label: 'Retrieval requested' },
  { key: 'RETRIEVAL_ASSIGNED', label: 'Valet assigned' },
  { key: 'RETRIEVING', label: 'Retrieval started' },
  { key: 'ON_THE_WAY', label: 'Vehicle on the way' },
  { key: 'READY_FOR_PICKUP', label: 'Vehicle ready for collection' },
];

function extractBusinessIdentifier(): string | null {
  const path = window.location.pathname;
  const match = path.match(/\/valet\/([^/]+)/);
  if (match && match[1]) {
    return decodeURIComponent(match[1]);
  }
  const params = new URLSearchParams(window.location.search);
  return params.get('biz') || params.get('business');
}

function getParkingStepIndex(status: string): number {
  const idx = PARKING_STEPS.findIndex((s) => s.key === status);
  if (idx >= 0) return idx;
  if (
    ['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP', 'COMPLETED'].includes(status)
  ) {
    return PARKING_STEPS.length;
  }
  return 0;
}

function getRetrievalStepIndex(status: string, onTheWay: boolean): number {
  if (status === 'RETRIEVAL_REQUESTED') return 0;
  if (status === 'RETRIEVAL_ASSIGNED') return 1;
  if (status === 'RETRIEVING') return onTheWay ? 3 : 2;
  if (status === 'READY_FOR_PICKUP') return 4;
  if (status === 'COMPLETED') return 5;
  return -1;
}

function RatingSelector({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="field">
      <label>{label}</label>
      <div className="stars">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            className={`star-btn ${value >= n ? 'active' : ''}`}
            onClick={() => onChange(n)}
            aria-label={`${label} ${n} stars`}
          >
            <Star size={18} fill={value >= n ? 'currentColor' : 'none'} />
          </button>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<ViewMode>('loading');
  const [business, setBusiness] = useState<CustomerBusinessInfo | null>(null);
  const [ticket, setTicket] = useState<CustomerTicket | null>(null);
  const [savedToken, setSavedToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [notifEnabled, setNotifEnabled] = useState(
    () => typeof Notification !== 'undefined' && Notification.permission === 'granted'
  );

  // Vehicle form state
  const [regNumber, setRegNumber] = useState('');
  const [vehicleType, setVehicleType] = useState('SEDAN');
  const [vehicleModel, setVehicleModel] = useState('');
  const [vehicleColor, setVehicleColor] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');

  // OTP state
  const [otpInput, setOtpInput] = useState('');
  const [otpError, setOtpError] = useState<string | null>(null);

  // Review state
  const [overallRating, setOverallRating] = useState(5);
  const [waitingRating, setWaitingRating] = useState(5);
  const [staffRating, setStaffRating] = useState(5);
  const [handlingRating, setHandlingRating] = useState(5);
  const [commRating, setCommRating] = useState(5);
  const [writtenFeedback, setWrittenFeedback] = useState('');

  const lastStatusRef = useRef<string | null>(null);
  const businessIdentifier = useMemo(() => extractBusinessIdentifier(), []);

  const maybeNotifyBrowser = useCallback(
    (next: CustomerTicket) => {
      const prev = lastStatusRef.current;
      lastStatusRef.current = next.session_status;
      if (!prev || prev === next.session_status) return;
      if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return;

      if (next.session_status === 'PARKED') {
        new Notification('Vehicle Parked — ValetIQ', {
          body: `Ticket ${next.ticket_code} is safely parked.`,
        });
      } else if (next.session_status === 'READY_FOR_PICKUP') {
        new Notification('Vehicle Ready for Pickup!', {
          body: `Ticket ${next.ticket_code} is ready at the valet desk.`,
        });
      }
    },
    []
  );

  const refreshTicket = useCallback(
    async (token: string) => {
      try {
        const updated = await customerApi.getTicketStatus(token);
        setTicket(updated);
        maybeNotifyBrowser(updated);
      } catch {
        // Ignore transient poll errors
      }
    },
    [maybeNotifyBrowser]
  );

  // Initial load: identify business from QR URL & check saved active ticket
  useEffect(() => {
    let active = true;
    async function init() {
      if (savedToken) {
        try {
          const existing = await customerApi.getTicket(savedToken);
          if (!active) return;
          if (existing.session_status !== 'COMPLETED' || !existing.review_submitted) {
            setTicket(existing);
            lastStatusRef.current = existing.session_status;
            setView('ticket');
            return;
          }
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setSavedToken(null);
        } catch {
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setSavedToken(null);
        }
      }

      if (!businessIdentifier) {
        if (active) {
          setError('No business QR identifier found in URL.');
          setView('invalid_qr');
        }
        return;
      }

      try {
        const biz = await customerApi.getBusiness(businessIdentifier);
        if (!active) return;
        setBusiness(biz);
        setView('landing');
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Invalid or inactive QR code.');
        setView('invalid_qr');
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [businessIdentifier, savedToken]);

  // Real-time WebSocket + 5s polling fallback while ticket is active
  useEffect(() => {
    const token = ticket?.customer_token;
    if (!token || view === 'thank_you') return;
    if (ticket?.session_status === 'COMPLETED' && ticket?.review_submitted) return;

    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/customer/${token}`);
    ws.onmessage = () => {
      refreshTicket(token);
    };

    const timer = window.setInterval(() => {
      refreshTicket(token);
    }, 5000);

    return () => {
      ws.close();
      window.clearInterval(timer);
    };
  }, [ticket?.customer_token, ticket?.session_status, ticket?.review_submitted, view, refreshTicket]);

  async function enableBrowserNotifications() {
    if (typeof Notification === 'undefined') return;
    const perm = await Notification.requestPermission();
    setNotifEnabled(perm === 'granted');
  }

  async function handleSubmitVehicle(e: FormEvent) {
    e.preventDefault();
    if (!business) return;
    setError(null);

    if (regNumber.trim().length < 4) {
      setError('Please enter a valid vehicle registration number.');
      return;
    }
    if (vehicleModel.trim().length < 2) {
      setError('Please enter your vehicle model.');
      return;
    }
    if (customerPhone.trim() && customerPhone.trim().length < 8) {
      setError('Contact number must be at least 8 digits if provided.');
      return;
    }

    setSubmitting(true);
    try {
      const created = await customerApi.createRequest({
        business_identifier: business.business_code,
        registration_number: regNumber.trim().toUpperCase(),
        vehicle_type: vehicleType,
        vehicle_model: vehicleModel.trim(),
        vehicle_color: vehicleColor.trim() || undefined,
        customer_name: customerName.trim() || undefined,
        customer_phone: customerPhone.trim() || undefined,
      });
      localStorage.setItem(TOKEN_STORAGE_KEY, created.customer_token);
      setSavedToken(created.customer_token);
      setTicket(created);
      lastStatusRef.current = created.session_status;
      setView('confirmation');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create valet request.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRequestRetrieval() {
    if (!ticket) return;
    setError(null);
    setSubmitting(true);
    try {
      const updated = await customerApi.requestRetrieval(ticket.customer_token);
      setTicket(updated);
      lastStatusRef.current = updated.session_status;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to request retrieval.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    if (!ticket) return;
    setOtpError(null);
    setSubmitting(true);
    try {
      const updated = await customerApi.verifyOtp(ticket.customer_token, otpInput.trim());
      setTicket(updated);
      lastStatusRef.current = updated.session_status;
      setOtpInput('');
    } catch (err) {
      setOtpError(err instanceof Error ? err.message : 'OTP verification failed.');
      await refreshTicket(ticket.customer_token);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSubmitReview(e: FormEvent) {
    e.preventDefault();
    if (!ticket) return;
    setError(null);
    setSubmitting(true);
    try {
      await customerApi.submitReview(ticket.customer_token, {
        overall_rating: overallRating,
        waiting_time_rating: waitingRating,
        staff_behavior_rating: staffRating,
        vehicle_handling_rating: handlingRating,
        communication_rating: commRating,
        written_feedback: writtenFeedback.trim() || undefined,
      });
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      setSavedToken(null);
      setView('thank_you');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit feedback.');
    } finally {
      setSubmitting(false);
    }
  }

  function startNewSession() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setSavedToken(null);
    setTicket(null);
    setRegNumber('');
    setVehicleModel('');
    setVehicleColor('');
    if (business) {
      setView('landing');
    } else {
      window.location.reload();
    }
  }

  const isRetrievalPhase =
    ticket &&
    ['RETRIEVAL_REQUESTED', 'RETRIEVAL_ASSIGNED', 'RETRIEVING', 'READY_FOR_PICKUP'].includes(
      ticket.session_status
    );

  return (
    <div className="mobile-shell">
      <header className="header-bar">
        <div className="brand-pill">
          <Car size={22} /> ValetIQ
        </div>
        {ticket && ticket.session_status !== 'COMPLETED' && (
          <span className="live-dot">Live Updates</span>
        )}
      </header>

      {error && (
        <div className="alert-error" role="alert">
          {error}
        </div>
      )}

      {view === 'loading' && (
        <div className="card" style={{ textAlign: 'center', padding: 36 }}>
          <p className="muted">Connecting to ValetIQ...</p>
        </div>
      )}

      {view === 'invalid_qr' && (
        <div className="card" style={{ textAlign: 'center' }}>
          <AlertTriangle size={40} color="#f59e0b" style={{ marginBottom: 10 }} />
          <h1 className="title-lg">QR Code Unavailable</h1>
          <p className="muted">
            This valet QR code is invalid, inactive, or has expired. Please scan the latest QR standee at the venue entrance or ask valet staff for assistance.
          </p>
        </div>
      )}

      {/* A. QR Landing Page */}
      {view === 'landing' && business && (
        <div className="card">
          <span className="badge green">{business.business_type}</span>
          <h1 className="title-lg" style={{ marginTop: 10 }}>
            {business.business_name}
          </h1>
          <p className="muted" style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 4 }}>
            <MapPin size={15} /> {business.address}
          </p>

          <div className="card-muted" style={{ margin: '18px 0' }}>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>Welcome to ValetIQ Express Valet</div>
            <div className="muted">
              No app download or account required. Submit your vehicle details to get a live digital valet ticket and request your car back anytime.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="badge blue">
                {business.pricing_configuration?.mode === 'WAIVED_BY_BUSINESS'
                  ? 'Complimentary Valet Service'
                  : `Valet Fee: ${business.pricing_configuration?.currency || 'INR'} ${business.pricing_configuration?.flat_fee ?? 0}`}
              </span>
            </div>
          </div>

          <button className="btn primary" onClick={() => setView('vehicle_form')}>
            <Car size={18} /> Request Valet Parking
          </button>
        </div>
      )}

      {/* B. Vehicle Details Form */}
      {view === 'vehicle_form' && business && (
        <form className="card" onSubmit={handleSubmitVehicle}>
          <h2 className="title-lg">Vehicle Details</h2>
          <p className="muted" style={{ marginBottom: 16 }}>
            For <strong>{business.business_name}</strong>
          </p>

          <div className="field">
            <label>Vehicle Registration Number *</label>
            <input
              value={regNumber}
              onChange={(e) => setRegNumber(e.target.value.toUpperCase())}
              placeholder="e.g. DL01AB1234"
              required
              minLength={4}
              maxLength={32}
            />
          </div>

          <div className="field">
            <label>Vehicle Type *</label>
            <div className="type-chips">
              {VEHICLE_TYPES.map((vt) => (
                <button
                  key={vt.id}
                  type="button"
                  className={`chip ${vehicleType === vt.id ? 'active' : ''}`}
                  onClick={() => setVehicleType(vt.id)}
                >
                  {vt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="field">
            <label>Vehicle Model *</label>
            <input
              value={vehicleModel}
              onChange={(e) => setVehicleModel(e.target.value)}
              placeholder="e.g. Honda City / Hyundai Creta"
              required
              minLength={2}
              maxLength={100}
            />
          </div>

          <div className="field">
            <label>Vehicle Colour (Optional)</label>
            <input
              value={vehicleColor}
              onChange={(e) => setVehicleColor(e.target.value)}
              placeholder="e.g. Pearl White"
              maxLength={32}
            />
          </div>

          <div className="field">
            <label>Your Name (Optional)</label>
            <input
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="Guest name"
              maxLength={120}
            />
          </div>

          <div className="field">
            <label>Contact Number (Optional)</label>
            <input
              type="tel"
              value={customerPhone}
              onChange={(e) => setCustomerPhone(e.target.value)}
              placeholder="For service communication if needed"
              maxLength={24}
            />
          </div>

          <div style={{ display: 'flex', gap: 10 }}>
            <button
              type="button"
              className="btn"
              style={{ flex: 1 }}
              onClick={() => {
                setError(null);
                setView('landing');
              }}
            >
              Back
            </button>
            <button type="submit" className="btn primary" style={{ flex: 2 }} disabled={submitting}>
              {submitting ? 'Creating Ticket...' : 'Confirm Valet Request'}
            </button>
          </div>
        </form>
      )}

      {/* C. Request Confirmation */}
      {view === 'confirmation' && ticket && (
        <div className="card">
          <div className="ticket-hero">
            <CheckCircle2 size={36} color="#10b981" />
            <div className="muted" style={{ marginTop: 6 }}>Valet Request Confirmed</div>
            <div className="ticket-code">{ticket.ticket_code}</div>
            <span className="badge green">{ticket.session_status.replace(/_/g, ' ')}</span>
          </div>

          <div className="card-muted" style={{ marginTop: 16 }}>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>
              {ticket.assigned_valet
                ? `Valet Assigned: ${ticket.assigned_valet.employee_name}`
                : 'Assigning nearest valet staff...'}
            </div>
            <div className="muted">
              {ticket.vehicle.registration_number} · {ticket.vehicle.vehicle_model}
              {ticket.vehicle.vehicle_color ? ` (${ticket.vehicle.vehicle_color})` : ''}
            </div>
          </div>

          <button
            className="btn primary"
            style={{ marginTop: 16 }}
            onClick={() => setView('ticket')}
          >
            View Live Valet Ticket
          </button>
        </div>
      )}

      {/* D, E, F, G. Active Valet Ticket, Retrieval, OTP Handover & Review */}
      {view === 'ticket' && ticket && (
        <>
          {/* Ticket Summary Header */}
          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <div className="muted" style={{ fontSize: 12 }}>VALET TICKET</div>
                <div style={{ fontSize: 24, fontWeight: 900, color: '#10b981', letterSpacing: '0.04em' }}>
                  {ticket.ticket_code}
                </div>
              </div>
              <span
                className={`badge ${
                  ticket.session_status === 'COMPLETED'
                    ? 'green'
                    : ticket.session_status === 'READY_FOR_PICKUP'
                    ? 'amber'
                    : 'blue'
                }`}
              >
                {ticket.session_status.replace(/_/g, ' ')}
              </span>
            </div>

            <div className="info-grid" style={{ marginTop: 14 }}>
              <div className="card-muted">
                <div className="muted" style={{ fontSize: 11 }}>VEHICLE</div>
                <div style={{ fontWeight: 700 }}>{ticket.vehicle.registration_number}</div>
                <div className="muted" style={{ fontSize: 12 }}>
                  {ticket.vehicle.vehicle_model}
                  {ticket.vehicle.vehicle_color ? ` · ${ticket.vehicle.vehicle_color}` : ''}
                </div>
              </div>
              <div className="card-muted">
                <div className="muted" style={{ fontSize: 11 }}>VENUE</div>
                <div style={{ fontWeight: 700 }}>{ticket.business.business_name}</div>
                <div className="muted" style={{ fontSize: 12 }}>{ticket.business.address}</div>
              </div>
            </div>

            {ticket.assigned_valet && (
              <div
                className="card-muted"
                style={{ marginTop: 10, display: 'flex', alignItems: 'center', gap: 10 }}
              >
                <UserCheck size={18} color="#38bdf8" />
                <div>
                  <div style={{ fontWeight: 700, fontSize: 14 }}>
                    {ticket.assigned_valet.employee_name}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    Assigned for {ticket.assigned_valet.assignment_type.toLowerCase()}
                  </div>
                </div>
              </div>
            )}

            {ticket.parking_location && (
              <div
                className="card-muted"
                style={{
                  marginTop: 10,
                  borderColor: 'rgba(16, 185, 129, 0.35)',
                  background: 'rgba(16, 185, 129, 0.08)',
                }}
              >
                <div className="muted" style={{ fontSize: 11, color: '#10b981', fontWeight: 700 }}>
                  PARKING LOCATION CONFIRMED
                </div>
                <div style={{ fontWeight: 700, marginTop: 2 }}>
                  {ticket.parking_location.facility_name}
                </div>
                <div className="muted" style={{ fontSize: 13 }}>
                  {ticket.parking_location.zone} · {ticket.parking_location.row} · Slot{' '}
                  <strong>{ticket.parking_location.slot_number}</strong>
                </div>
              </div>
            )}
          </div>

          {/* Optional Browser Notification Opt-in */}
          {typeof Notification !== 'undefined' && !notifEnabled && ticket.session_status !== 'COMPLETED' && (
            <div
              className="card-muted"
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
                <Bell size={16} color="#38bdf8" />
                <span>Get browser alerts when parked or ready</span>
              </div>
              <button className="btn sm" onClick={enableBrowserNotifications}>
                Enable
              </button>
            </div>
          )}

          {/* D. Active Parking Status Stepper */}
          {!isRetrievalPhase && ticket.session_status !== 'COMPLETED' && (
            <div className="card">
              <h3 className="title-md">Parking Status</h3>
              <div className="stepper">
                {PARKING_STEPS.map((step, idx) => {
                  const currentIdx = getParkingStepIndex(ticket.session_status);
                  const isDone = idx < currentIdx || (ticket.session_status === 'PARKED' && idx === 4);
                  const isCurrent = idx === currentIdx && ticket.session_status !== 'PARKED';
                  return (
                    <div
                      key={step.key}
                      className={`step-row ${isDone ? 'done' : isCurrent ? 'current' : ''}`}
                    >
                      <div className="step-dot">{isDone ? <Check size={13} /> : idx + 1}</div>
                      <div>
                        <div style={{ fontWeight: isDone || isCurrent ? 700 : 500 }}>
                          {step.label}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {ticket.session_status === 'PARKED' && (
                <button
                  className="btn primary"
                  style={{ marginTop: 18 }}
                  onClick={handleRequestRetrieval}
                  disabled={submitting}
                >
                  <Car size={18} />
                  {submitting ? 'Requesting Retrieval...' : 'Retrieve My Vehicle'}
                </button>
              )}
            </div>
          )}

          {/* E. Vehicle Retrieval Progress */}
          {isRetrievalPhase && (
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h3 className="title-md" style={{ margin: 0 }}>Vehicle Retrieval</h3>
                {ticket.estimated_retrieval_eta_sec != null && ticket.session_status !== 'READY_FOR_PICKUP' && (
                  <span className="badge blue">
                    <Clock size={12} /> ~{Math.max(1, Math.round(ticket.estimated_retrieval_eta_sec / 60))} min ETA
                  </span>
                )}
              </div>

              <div className="stepper" style={{ marginTop: 14 }}>
                {RETRIEVAL_STEPS.map((step, idx) => {
                  const currentIdx = getRetrievalStepIndex(
                    ticket.session_status,
                    ticket.retrieval_on_the_way
                  );
                  const isDone = idx < currentIdx || (ticket.session_status === 'READY_FOR_PICKUP' && idx === 4);
                  const isCurrent = idx === currentIdx && ticket.session_status !== 'READY_FOR_PICKUP';
                  return (
                    <div
                      key={step.key}
                      className={`step-row ${isDone ? 'done' : isCurrent ? 'current' : ''}`}
                    >
                      <div className="step-dot">{isDone ? <Check size={13} /> : idx + 1}</div>
                      <div style={{ fontWeight: isDone || isCurrent ? 700 : 500 }}>
                        {step.label}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* F. Handover Verification (OTP) */}
          {ticket.session_status === 'READY_FOR_PICKUP' && (
            <form className="card" onSubmit={handleVerifyOtp}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                <KeyRound size={20} color="#10b981" />
                <h3 className="title-md" style={{ margin: 0 }}>Handover Verification</h3>
              </div>
              <p className="muted" style={{ marginBottom: 12 }}>
                Your vehicle is ready at the valet desk. Verify the 6-digit handover OTP below to complete pickup.
              </p>

              {ticket.handover_verification.otp_code && (
                <div style={{ marginBottom: 14 }}>
                  <div className="muted" style={{ fontSize: 12, textAlign: 'center', marginBottom: 6 }}>
                    YOUR HANDOVER OTP
                  </div>
                  <div className="otp-box">{ticket.handover_verification.otp_code}</div>
                </div>
              )}

              {otpError && (
                <div className="alert-error" style={{ marginBottom: 12 }}>
                  {otpError}
                </div>
              )}

              {ticket.handover_verification.otp_locked ? (
                <div className="alert-error">
                  Maximum OTP attempts reached. Please ask the valet supervisor for Admin PIN handover override.
                </div>
              ) : (
                <>
                  <div className="field">
                    <label>
                      Enter 6-Digit OTP ({ticket.handover_verification.otp_attempts_remaining} attempts left)
                    </label>
                    <input
                      inputMode="numeric"
                      value={otpInput}
                      onChange={(e) => setOtpInput(e.target.value)}
                      placeholder="Enter OTP"
                      required
                      minLength={4}
                      maxLength={10}
                    />
                  </div>
                  <button type="submit" className="btn primary" disabled={submitting}>
                    <ShieldCheck size={18} />
                    {submitting ? 'Verifying...' : 'Verify OTP & Complete Handover'}
                  </button>
                </>
              )}
            </form>
          )}

          {/* G. Customer Feedback */}
          {ticket.session_status === 'COMPLETED' && !ticket.review_submitted && (
            <form className="card" onSubmit={handleSubmitReview}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                <Sparkles size={20} color="#10b981" />
                <h3 className="title-md" style={{ margin: 0 }}>Rate Your Valet Experience</h3>
              </div>
              <p className="muted" style={{ marginBottom: 14 }}>
                Handover complete! Share quick feedback to help us improve.
              </p>

              <RatingSelector label="Overall Experience" value={overallRating} onChange={setOverallRating} />
              <RatingSelector label="Waiting Time" value={waitingRating} onChange={setWaitingRating} />
              <RatingSelector label="Valet Staff Behaviour" value={staffRating} onChange={setStaffRating} />
              <RatingSelector label="Vehicle Handling" value={handlingRating} onChange={setHandlingRating} />
              <RatingSelector label="Communication & Updates" value={commRating} onChange={setCommRating} />

              <div className="field">
                <label>Written Feedback (Optional)</label>
                <textarea
                  rows={3}
                  value={writtenFeedback}
                  onChange={(e) => setWrittenFeedback(e.target.value)}
                  placeholder="Anything you'd like us to know..."
                  maxLength={1500}
                />
              </div>

              <button type="submit" className="btn primary" disabled={submitting}>
                {submitting ? 'Submitting Review...' : 'Submit Feedback'}
              </button>
            </form>
          )}
        </>
      )}

      {view === 'thank_you' && (
        <div className="card" style={{ textAlign: 'center' }}>
          <CheckCircle2 size={44} color="#10b981" style={{ marginBottom: 10 }} />
          <h2 className="title-lg">Thank You!</h2>
          <p className="muted" style={{ marginBottom: 18 }}>
            Your valet session is complete and your feedback has been recorded. Have a safe drive!
          </p>
          <button className="btn" onClick={startNewSession}>
            Return to Venue Page
          </button>
        </div>
      )}
    </div>
  );
}
