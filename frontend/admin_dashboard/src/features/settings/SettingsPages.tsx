import React, { useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import {
  AlertDialog,
  Badge,
  Button,
  Dialog,
  ErrorState,
  Input,
  LoadingButton,
  PageHeader,
  Skeleton,
  Surface,
  ThemeSwitcher,
} from '../../design-system';
import type { PanelState, QrInfo } from '../../hooks/useCommandData';
import type { AuthUser, BusinessItem } from '../../types';

export const QrSettingsPage: React.FC<{
  qrInfo: PanelState<QrInfo | null>;
  businessName: string;
  onRegenerate: () => Promise<void>;
  onToggleStatus: (nextActive: boolean) => Promise<void>;
  onRetry: () => void;
}> = ({ qrInfo, businessName, onRegenerate, onToggleStatus, onRetry }) => {
  const [standeeOpen, setStandeeOpen] = useState(false);
  const [regenOpen, setRegenOpen] = useState(false);

  const downloadSvg = (elementId: string, filename: string) => {
    const svg = document.getElementById(elementId);
    if (!svg) return;
    const xml = new XMLSerializer().serializeToString(svg);
    const blob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <PageHeader title="Entrance QR Management" subtitle="Generate, download, regenerate, or pause guest QR onboarding" />
      {qrInfo.loading ? (
        <Surface><Skeleton height={180} /></Surface>
      ) : qrInfo.error || !qrInfo.data ? (
        <ErrorState message={qrInfo.error || 'QR configuration unavailable'} onRetry={onRetry} />
      ) : (
        <Surface style={{ display: 'flex', gap: 20, alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ background: '#FFFFFF', padding: 14, borderRadius: 12, opacity: qrInfo.data.qr_active ? 1 : 0.45 }}>
            <QRCodeSVG id="cmd-qr-svg" value={qrInfo.data.qr_url} size={156} bgColor="#FFFFFF" fgColor="#090B10" />
          </div>
          <div style={{ flex: 1, minWidth: 240 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <strong style={{ fontSize: 15 }}>{businessName}</strong>
              <Badge tone={qrInfo.data.qr_active ? 'ok' : 'danger'}>
                {qrInfo.data.qr_active ? 'Active' : 'Deactivated'}
              </Badge>
            </div>
            <div style={{ fontSize: 12, color: 'var(--viq-text-muted)' }}>Configured Guest URL</div>
            <code style={{ display: 'block', padding: 8, borderRadius: 8, background: 'var(--viq-bg-canvas)', fontSize: 12, marginTop: 4, wordBreak: 'break-all' }}>
              {qrInfo.data.qr_url}
            </code>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
              <Button variant="primary" size="sm" onClick={() => setStandeeOpen(true)}>Standee View</Button>
              <Button size="sm" onClick={() => downloadSvg('cmd-qr-svg', `valetiq-qr-${qrInfo.data!.business_code}.svg`)}>Download SVG</Button>
              <Button size="sm" onClick={() => setRegenOpen(true)}>Regenerate QR</Button>
              <Button size="sm" variant={qrInfo.data.qr_active ? 'danger' : 'secondary'} onClick={() => onToggleStatus(!qrInfo.data!.qr_active)}>
                {qrInfo.data.qr_active ? 'Deactivate QR' : 'Activate QR'}
              </Button>
            </div>
          </div>
        </Surface>
      )}

      {qrInfo.data && (
        <Dialog open={standeeOpen} onOpenChange={setStandeeOpen} title={businessName} description="Scan with smartphone camera to request valet parking.">
          <div style={{ textAlign: 'center' }}>
            <div style={{ background: '#FFFFFF', padding: 16, borderRadius: 12, display: 'inline-block', marginBottom: 14 }}>
              <QRCodeSVG id="standee-qr-svg" value={qrInfo.data.qr_url} size={220} bgColor="#FFFFFF" fgColor="#090B10" />
            </div>
            <div style={{ display: 'flex', justifyContent: 'center', gap: 8 }}>
              <Button variant="primary" onClick={() => downloadSvg('standee-qr-svg', `valetiq-standee-${qrInfo.data!.business_code}.svg`)}>Download QR</Button>
              <Button onClick={() => setStandeeOpen(false)}>Close</Button>
            </div>
          </div>
        </Dialog>
      )}

      <AlertDialog
        open={regenOpen}
        onOpenChange={setRegenOpen}
        title="Regenerate Entrance QR?"
        description="Regenerating issues a new qr_token immediately. Previously printed QR standees will stop working."
        confirmLabel="Regenerate QR"
        destructive
        onConfirm={() => { void onRegenerate(); }}
      />
    </div>
  );
};

export const VenueSettingsPage: React.FC<{
  business: BusinessItem | undefined;
  onUpdateAdminPin: (pin: string, reason: string, currentPin?: string) => Promise<void>;
}> = ({ business, onUpdateAdminPin }) => {
  const [pinOpen, setPinOpen] = useState(false);
  const [currentPin, setCurrentPin] = useState('');
  const [newPin, setNewPin] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <PageHeader title="Venue Settings & Override PIN" subtitle="Business configuration and emergency handover PIN management" />
      <Surface>
        <strong style={{ fontSize: 14 }}>{business?.business_name || 'Selected Venue'}</strong>
        <div style={{ fontSize: 13, color: 'var(--viq-text-secondary)', marginTop: 6 }}>
          Code: <strong className="viq-tabular">{business?.business_code || '—'}</strong> · Type: {business?.business_type || '—'}
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--viq-text-muted)', marginTop: 4 }}>
          Address: {business?.address || '—'}
        </div>
        <div style={{ marginTop: 16 }}>
          <Button variant="primary" onClick={() => { setPinError(null); setPinOpen(true); }}>
            Update Admin Override PIN
          </Button>
        </div>
      </Surface>

      <Dialog
        open={pinOpen}
        onOpenChange={(open) => {
          setPinOpen(open);
          if (!open) {
            setCurrentPin('');
            setNewPin('');
            setReason('');
            setPinError(null);
          }
        }}
        title="Update Admin Override PIN"
        description="Used for emergency desk handover when guest OTP cannot be verified (4–12 characters)."
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setPinError(null);
            setSaving(true);
            try {
              await onUpdateAdminPin(newPin, reason.trim(), currentPin || undefined);
              setCurrentPin('');
              setNewPin('');
              setReason('');
              setPinOpen(false);
            } catch (err) {
              setPinError(err instanceof Error ? err.message : 'Unable to update Admin Override PIN');
            } finally {
              setSaving(false);
            }
          }}
          style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
        >
          {pinError && <ErrorState message={pinError} />}
          <Input
            label="Current PIN (required when rotating existing PIN)"
            type="password"
            value={currentPin}
            onChange={(e) => setCurrentPin(e.target.value)}
            maxLength={12}
          />
          <Input
            label="New Admin Override PIN *"
            type="password"
            value={newPin}
            onChange={(e) => setNewPin(e.target.value)}
            required
            minLength={4}
            maxLength={12}
          />
          <Input
            label="Mandatory Audit Reason *"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
            minLength={3}
            placeholder="Approved credential rotation"
          />
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <Button type="button" onClick={() => setPinOpen(false)}>Cancel</Button>
            <LoadingButton type="submit" variant="primary" loading={saving}>Save PIN</LoadingButton>
          </div>
        </form>
      </Dialog>
    </div>
  );
};

export const AccountPage: React.FC<{
  auth: AuthUser;
  onLogout: () => void;
}> = ({ auth, onLogout }) => (
  <div>
    <PageHeader title="Account & Preferences" subtitle="Operator session details and display theme" />
    <Surface style={{ display: 'flex', flexDirection: 'column', gap: 14, maxWidth: 480 }}>
      <div style={{ fontSize: 13 }}>Role: <Badge tone="accent">{auth.role}</Badge></div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 13 }}>Display Theme</span>
        <ThemeSwitcher />
      </div>
      <div>
        <Button variant="danger" onClick={onLogout}>Sign Out</Button>
      </div>
    </Surface>
  </div>
);
