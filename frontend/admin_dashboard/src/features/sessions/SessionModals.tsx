import React, { useState } from 'react';
import { Button, Dialog, Input, LoadingButton, SearchInput, Select, Surface } from '../../design-system';
import type { SpaceItem, ValetSessionItem } from '../../types';

export const WalkInModal: React.FC<{
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (payload: {
    registration_number: string;
    vehicle_model: string;
    vehicle_type: string;
    vehicle_size: string;
    vehicle_color?: string;
    customer_name?: string;
    customer_phone?: string;
  }) => Promise<void>;
}> = ({ open, onOpenChange, onSubmit }) => {
  const [reg, setReg] = useState('');
  const [type, setType] = useState('SEDAN');
  const [model, setModel] = useState('');
  const [color, setColor] = useState('');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const sizeMap: Record<string, string> = { MOTORCYCLE: 'COMPACT', HATCHBACK: 'COMPACT', SUV: 'LARGE', LUXURY: 'LARGE' };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await onSubmit({
        registration_number: reg.trim().toUpperCase(),
        vehicle_model: model.trim(),
        vehicle_type: type,
        vehicle_size: sizeMap[type] || 'STANDARD',
        vehicle_color: color.trim() || undefined,
        customer_name: name.trim() || undefined,
        customer_phone: phone.trim() || undefined,
      });
      setReg(''); setModel(''); setColor(''); setName(''); setPhone('');
      onOpenChange(false);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New Walk-in Valet Request" description="Create a valet ticket when a guest asks directly at the desk.">
      <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <Input label="Registration Number *" value={reg} onChange={(e) => setReg(e.target.value.toUpperCase())} required minLength={4} placeholder="DL01AB1234" />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <Select
            label="Vehicle Type"
            value={type}
            onChange={(e) => setType(e.target.value)}
            options={[
              { value: 'SEDAN', label: 'Sedan' },
              { value: 'SUV', label: 'SUV' },
              { value: 'HATCHBACK', label: 'Hatchback' },
              { value: 'MOTORCYCLE', label: 'Motorcycle' },
              { value: 'LUXURY', label: 'Luxury / Van' },
            ]}
          />
          <Input label="Colour (Optional)" value={color} onChange={(e) => setColor(e.target.value)} placeholder="White" />
        </div>
        <Input label="Vehicle Model *" value={model} onChange={(e) => setModel(e.target.value)} required minLength={2} placeholder="Honda City" />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <Input label="Guest Name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Optional" />
          <Input label="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Optional" />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
          <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
          <LoadingButton type="submit" variant="primary" loading={submitting} loadingText="Creating...">Create Ticket</LoadingButton>
        </div>
      </form>
    </Dialog>
  );
};

export const FetchCarModal: React.FC<{
  open: boolean;
  onOpenChange: (open: boolean) => void;
  sessions: ValetSessionItem[];
  onFetch: (session: ValetSessionItem) => Promise<void>;
}> = ({ open, onOpenChange, sessions, onFetch }) => {
  const [query, setQuery] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const parked = sessions.filter((s) => s.session_status === 'PARKED').filter((s) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return s.ticket_code.toLowerCase().includes(q) || (s.registration_number || '').toLowerCase().includes(q) || (s.customer_name || '').toLowerCase().includes(q);
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Fetch Parked Vehicle" description="Search parked vehicles by ticket, plate, or guest name.">
      <SearchInput value={query} onChange={setQuery} placeholder="Search VIQ-..., plate, or guest..." />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 12, maxHeight: 280, overflowY: 'auto' }}>
        {parked.map((s) => (
          <Surface key={s.session_id} elevated style={{ padding: '10px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <div>
              <div className="viq-tabular" style={{ fontWeight: 700, fontSize: 13 }}>{s.ticket_code} · {s.registration_number}</div>
              <div style={{ fontSize: 12, color: 'var(--viq-text-secondary)' }}>{s.vehicle_model}</div>
            </div>
            <LoadingButton
              size="sm"
              variant="primary"
              loading={busyId === s.session_id}
              onClick={async () => {
                setBusyId(s.session_id);
                try {
                  await onFetch(s);
                  onOpenChange(false);
                } finally {
                  setBusyId(null);
                }
              }}
            >
              Fetch Car
            </LoadingButton>
          </Surface>
        ))}
        {parked.length === 0 && (
          <div style={{ textAlign: 'center', color: 'var(--viq-text-muted)', padding: 16, fontSize: 13 }}>
            No parked vehicles match your search.
          </div>
        )}
      </div>
    </Dialog>
  );
};

export const EditSessionModal: React.FC<{
  session: ValetSessionItem | null;
  onOpenChange: (open: boolean) => void;
  onSubmit: (sessionId: string, payload: Record<string, string | undefined>) => Promise<void>;
}> = ({ session, onOpenChange, onSubmit }) => {
  const [reg, setReg] = useState(session?.registration_number || '');
  const [model, setModel] = useState(session?.vehicle_model || '');
  const [type, setType] = useState(session?.vehicle_type || 'SEDAN');
  const [color, setColor] = useState(session?.vehicle_color || '');
  const [name, setName] = useState(session?.customer_name || '');
  const [phone, setPhone] = useState(session?.customer_phone?.startsWith('WEB-') ? '' : (session?.customer_phone || ''));
  const [submitting, setSubmitting] = useState(false);

  React.useEffect(() => {
    if (session) {
      setReg(session.registration_number || '');
      setModel(session.vehicle_model || '');
      setType(session.vehicle_type || 'SEDAN');
      setColor(session.vehicle_color || '');
      setName(session.customer_name || '');
      setPhone(session.customer_phone?.startsWith('WEB-') ? '' : (session.customer_phone || ''));
    }
  }, [session]);

  if (!session) return null;
  return (
    <Dialog open={Boolean(session)} onOpenChange={onOpenChange} title={`Edit Ticket ${session.ticket_code}`}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setSubmitting(true);
          try {
            await onSubmit(session.session_id, {
              registration_number: reg.trim().toUpperCase(),
              vehicle_model: model.trim(),
              vehicle_type: type,
              vehicle_color: color.trim(),
              customer_name: name.trim(),
              customer_phone: phone.trim() || undefined,
            });
            onOpenChange(false);
          } finally {
            setSubmitting(false);
          }
        }}
        style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
      >
        <Input label="Registration Number" value={reg} onChange={(e) => setReg(e.target.value.toUpperCase())} required minLength={4} />
        <Input label="Vehicle Model" value={model} onChange={(e) => setModel(e.target.value)} required minLength={2} />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <Select label="Vehicle Type" value={type} onChange={(e) => setType(e.target.value)} options={[{ value: 'SEDAN', label: 'Sedan' }, { value: 'SUV', label: 'SUV' }, { value: 'HATCHBACK', label: 'Hatchback' }, { value: 'MOTORCYCLE', label: 'Motorcycle' }, { value: 'LUXURY', label: 'Luxury / Van' }]} />
          <Input label="Colour" value={color} onChange={(e) => setColor(e.target.value)} />
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <Input label="Guest Name" value={name} onChange={(e) => setName(e.target.value)} />
          <Input label="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
          <LoadingButton type="submit" variant="primary" loading={submitting}>Save Changes</LoadingButton>
        </div>
      </form>
    </Dialog>
  );
};

export const ChangeSlotModal: React.FC<{
  session: ValetSessionItem | null;
  spaces: (SpaceItem & { facility_name: string })[];
  onOpenChange: (open: boolean) => void;
  onSubmit: (sessionId: string, spaceId: string, reason: string) => Promise<void>;
}> = ({ session, spaces, onOpenChange, onSubmit }) => {
  const [spaceId, setSpaceId] = useState(spaces[0]?.space_id || '');
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  React.useEffect(() => {
    setSpaceId(spaces[0]?.space_id || '');
    setReason('');
  }, [spaces, session]);

  if (!session) return null;
  return (
    <Dialog open={Boolean(session)} onOpenChange={onOpenChange} title={`Change Slot (${session.ticket_code})`}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!spaceId) return;
          setSubmitting(true);
          try {
            await onSubmit(session.session_id, spaceId, reason || 'Admin slot override');
            onOpenChange(false);
          } finally {
            setSubmitting(false);
          }
        }}
        style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
      >
        <Select
          label="Available Parking Slot"
          value={spaceId}
          onChange={(e) => setSpaceId(e.target.value)}
          options={spaces.map((sp) => ({
            value: sp.space_id,
            label: `${sp.facility_name} — ${sp.zone} / ${sp.row_label} / Slot ${sp.slot_number}`,
          }))}
        />
        <Input label="Audit Reason *" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} placeholder="Moved to closer bay" />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
          <LoadingButton type="submit" variant="primary" disabled={!spaceId} loading={submitting}>Update Slot</LoadingButton>
        </div>
      </form>
    </Dialog>
  );
};

export const PinHandoverModal: React.FC<{
  session: ValetSessionItem | null;
  onOpenChange: (open: boolean) => void;
  onSubmit: (sessionId: string, pin: string, reason: string) => Promise<void>;
}> = ({ session, onOpenChange, onSubmit }) => {
  const [pin, setPin] = useState('');
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (!session) return null;
  return (
    <Dialog open={Boolean(session)} onOpenChange={onOpenChange} title="Admin PIN Emergency Handover" description={`Ticket ${session.ticket_code} (${session.registration_number || 'N/A'}). Logged to audit trail.`}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setSubmitting(true);
          try {
            await onSubmit(session.session_id, pin, reason);
            setPin(''); setReason('');
            onOpenChange(false);
          } finally {
            setSubmitting(false);
          }
        }}
        style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
      >
        <Input label="Admin Override PIN *" type="password" value={pin} onChange={(e) => setPin(e.target.value)} required minLength={4} />
        <Input label="Mandatory Audit Reason *" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={5} placeholder="Verified physical ID at desk" />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
          <LoadingButton type="submit" variant="danger" loading={submitting}>Authorize Handover</LoadingButton>
        </div>
      </form>
    </Dialog>
  );
};

export const CancelSessionModal: React.FC<{
  session: ValetSessionItem | null;
  onOpenChange: (open: boolean) => void;
  onSubmit: (sessionId: string, reason: string) => Promise<void>;
}> = ({ session, onOpenChange, onSubmit }) => {
  const [reason, setReason] = useState('Customer cancelled at desk');
  const [submitting, setSubmitting] = useState(false);

  if (!session) return null;
  return (
    <Dialog open={Boolean(session)} onOpenChange={onOpenChange} title={`Cancel Ticket ${session.ticket_code}`} description="This releases the reserved/occupied bay and cancels active valet assignments." dismissible={false}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setSubmitting(true);
          try {
            await onSubmit(session.session_id, reason);
            onOpenChange(false);
          } finally {
            setSubmitting(false);
          }
        }}
        style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
      >
        <Input label="Cancellation Reason *" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={2} />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button type="button" onClick={() => onOpenChange(false)}>Keep Session</Button>
          <LoadingButton type="submit" variant="danger" loading={submitting}>Confirm Cancel</LoadingButton>
        </div>
      </form>
    </Dialog>
  );
};
