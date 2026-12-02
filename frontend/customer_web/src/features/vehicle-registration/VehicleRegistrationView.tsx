import React, { useState, type FormEvent } from 'react';
import { ArrowLeft } from 'lucide-react';
import { GuestActionButton } from '../../design-system/GuestComponents';
import type { CreateValetRequestPayload, CustomerBusinessInfo } from '../../types/guest';

const VEHICLE_TYPES = [
  { id: 'SEDAN', label: 'Sedan' },
  { id: 'SUV', label: 'SUV' },
  { id: 'HATCHBACK', label: 'Hatchback' },
  { id: 'MOTORCYCLE', label: 'Motorcycle' },
  { id: 'LUXURY', label: 'Luxury / Van' },
];

export interface VehicleRegistrationDraft {
  registrationNumber: string;
  vehicleType: string;
  vehicleModel: string;
  vehicleColor: string;
  customerName: string;
  customerPhone: string;
}

interface FieldErrors {
  registrationNumber?: string;
  vehicleModel?: string;
  customerPhone?: string;
}

interface VehicleRegistrationViewProps {
  business: CustomerBusinessInfo;
  draft: VehicleRegistrationDraft;
  onChangeDraft: (next: VehicleRegistrationDraft) => void;
  onSubmit: (payload: CreateValetRequestPayload) => Promise<void>;
  onBack: () => void;
  submitting: boolean;
  error: string | null;
}

export const VehicleRegistrationView: React.FC<VehicleRegistrationViewProps> = ({
  business,
  draft,
  onChangeDraft,
  onSubmit,
  onBack,
  submitting,
  error,
}) => {
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  const validateAll = (next: VehicleRegistrationDraft): FieldErrors => {
    const errs: FieldErrors = {};
    if (next.registrationNumber.trim().length < 4) {
      errs.registrationNumber = 'Enter a valid vehicle registration number (at least 4 characters).';
    }
    if (next.vehicleModel.trim().length < 2) {
      errs.vehicleModel = 'Enter your vehicle make and model.';
    }
    const phone = next.customerPhone.trim();
    if (phone && phone.length < 8) {
      errs.customerPhone = 'Contact number must be at least 8 digits if provided.';
    }
    return errs;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const errs = validateAll(draft);
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;

    await onSubmit({
      business_identifier: business.business_code,
      registration_number: draft.registrationNumber.trim().toUpperCase(),
      vehicle_type: draft.vehicleType,
      vehicle_model: draft.vehicleModel.trim(),
      vehicle_color: draft.vehicleColor.trim() || undefined,
      customer_name: draft.customerName.trim() || undefined,
      customer_phone: draft.customerPhone.trim() || undefined,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="guest-card" noValidate>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
        <button
          type="button"
          onClick={onBack}
          aria-label="Back to venue overview"
          className="guest-icon-btn"
        >
          <ArrowLeft size={16} />
        </button>
        <div>
          <h1 className="guest-page-title" style={{ margin: 0 }}>Vehicle Check-In</h1>
          <div style={{ fontSize: 12.5, color: 'var(--viq-guest-muted)' }}>{business.business_name}</div>
        </div>
      </div>

      {error && (
        <div role="alert" className="guest-alert-banner" style={{ marginBottom: 14 }}>
          {error}
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="guest-field">
          <label htmlFor="guest-reg-number">Registration / Plate Number *</label>
          <input
            id="guest-reg-number"
            type="text"
            autoCapitalize="characters"
            autoComplete="off"
            required
            aria-invalid={Boolean(fieldErrors.registrationNumber)}
            aria-describedby={fieldErrors.registrationNumber ? 'guest-reg-error' : undefined}
            placeholder="DL01AB1234"
            value={draft.registrationNumber}
            onChange={(e) => {
              const next = { ...draft, registrationNumber: e.target.value.toUpperCase() };
              onChangeDraft(next);
              if (fieldErrors.registrationNumber && next.registrationNumber.trim().length >= 4) {
                setFieldErrors((prev) => ({ ...prev, registrationNumber: undefined }));
              }
            }}
          />
          {fieldErrors.registrationNumber && (
            <span id="guest-reg-error" role="alert" style={{ fontSize: 12, color: 'var(--viq-guest-danger-text)', fontWeight: 600 }}>
              {fieldErrors.registrationNumber}
            </span>
          )}
        </div>

        <fieldset className="guest-fieldset">
          <legend>Vehicle Category *</legend>
          <div className="guest-type-grid">
            {VEHICLE_TYPES.map((vt) => {
              const selected = draft.vehicleType === vt.id;
              return (
                <button
                  key={vt.id}
                  type="button"
                  aria-pressed={selected}
                  className={`guest-chip-btn ${selected ? 'is-selected' : ''}`}
                  onClick={() => onChangeDraft({ ...draft, vehicleType: vt.id })}
                >
                  {vt.label}
                </button>
              );
            })}
          </div>
        </fieldset>

        <div className="guest-field-row">
          <div className="guest-field">
            <label htmlFor="guest-vehicle-model">Vehicle Model *</label>
            <input
              id="guest-vehicle-model"
              type="text"
              required
              aria-invalid={Boolean(fieldErrors.vehicleModel)}
              aria-describedby={fieldErrors.vehicleModel ? 'guest-model-error' : undefined}
              placeholder="e.g. Porsche Macan"
              value={draft.vehicleModel}
              onChange={(e) => {
                const next = { ...draft, vehicleModel: e.target.value };
                onChangeDraft(next);
                if (fieldErrors.vehicleModel && next.vehicleModel.trim().length >= 2) {
                  setFieldErrors((prev) => ({ ...prev, vehicleModel: undefined }));
                }
              }}
            />
            {fieldErrors.vehicleModel && (
              <span id="guest-model-error" role="alert" style={{ fontSize: 12, color: 'var(--viq-guest-danger-text)', fontWeight: 600 }}>
                {fieldErrors.vehicleModel}
              </span>
            )}
          </div>

          <div className="guest-field">
            <label htmlFor="guest-vehicle-color">Colour (Optional)</label>
            <input
              id="guest-vehicle-color"
              type="text"
              placeholder="e.g. Obsidian Black"
              value={draft.vehicleColor}
              onChange={(e) => onChangeDraft({ ...draft, vehicleColor: e.target.value })}
            />
          </div>
        </div>

        <div className="guest-field-row">
          <div className="guest-field">
            <label htmlFor="guest-customer-name">Your Name (Optional)</label>
            <input
              id="guest-customer-name"
              type="text"
              autoComplete="name"
              placeholder="Guest name"
              value={draft.customerName}
              onChange={(e) => onChangeDraft({ ...draft, customerName: e.target.value })}
            />
          </div>

          <div className="guest-field">
            <label htmlFor="guest-customer-phone">Phone (Optional)</label>
            <input
              id="guest-customer-phone"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              aria-invalid={Boolean(fieldErrors.customerPhone)}
              aria-describedby={fieldErrors.customerPhone ? 'guest-phone-error' : undefined}
              placeholder="+91 98..."
              value={draft.customerPhone}
              onChange={(e) => {
                const next = { ...draft, customerPhone: e.target.value };
                onChangeDraft(next);
                const p = next.customerPhone.trim();
                if (fieldErrors.customerPhone && (!p || p.length >= 8)) {
                  setFieldErrors((prev) => ({ ...prev, customerPhone: undefined }));
                }
              }}
            />
            {fieldErrors.customerPhone && (
              <span id="guest-phone-error" role="alert" style={{ fontSize: 12, color: 'var(--viq-guest-danger-text)', fontWeight: 600 }}>
                {fieldErrors.customerPhone}
              </span>
            )}
          </div>
        </div>

        <GuestActionButton type="submit" disabled={submitting} aria-busy={submitting}>
          {submitting ? 'Issuing Digital Pass...' : 'Confirm & Request Valet'}
        </GuestActionButton>
      </div>
    </form>
  );
};
