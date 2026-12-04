import React, { useId, useState } from 'react';
import { AlertTriangle, ChevronLeft, ChevronRight, Loader2, Search, WifiOff } from 'lucide-react';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const BTN_STYLES: Record<ButtonVariant, React.CSSProperties> = {
  primary: { background: 'var(--viq-accent)', color: 'var(--viq-on-accent)', borderColor: 'var(--viq-accent)' },
  secondary: { background: 'var(--viq-bg-surface)', color: 'var(--viq-text-primary)', borderColor: 'var(--viq-border-subtle)' },
  ghost: { background: 'transparent', color: 'var(--viq-text-secondary)', borderColor: 'transparent' },
  danger: { background: 'var(--viq-danger)', color: '#FFFFFF', borderColor: 'var(--viq-danger)' },
};

const BTN_SIZES: Record<ButtonSize, React.CSSProperties> = {
  sm: { padding: '5px 10px', fontSize: 12, borderRadius: 'var(--viq-radius-sm)' },
  md: { padding: '8px 14px', fontSize: 13, borderRadius: 'var(--viq-radius-md)' },
  lg: { padding: '11px 18px', fontSize: 14, borderRadius: 'var(--viq-radius-md)' },
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = 'secondary', size = 'md', style, children, disabled, ...rest }, ref) => (
    <button
      ref={ref}
      disabled={disabled}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 6,
        borderWidth: 1,
        borderStyle: 'solid',
        fontFamily: 'var(--viq-font-sans)',
        fontWeight: 600,
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.5 : 1,
        transition: 'background var(--viq-transition-fast)',
        ...BTN_STYLES[variant],
        ...BTN_SIZES[size],
        ...style,
      }}
      {...rest}
    >
      {children}
    </button>
  )
);
Button.displayName = 'Button';

export interface IconButtonProps extends ButtonProps {
  label: string;
}

export const IconButton = React.forwardRef<HTMLButtonElement, IconButtonProps>(
  ({ label, children, style, ...rest }, ref) => (
    <Button
      ref={ref}
      aria-label={label}
      title={label}
      style={{ padding: '7px', ...style }}
      {...rest}
    >
      {children}
    </Button>
  )
);
IconButton.displayName = 'IconButton';

export interface LoadingButtonProps extends ButtonProps {
  loading?: boolean;
  loadingText?: string;
}

export const LoadingButton: React.FC<LoadingButtonProps> = ({
  loading = false,
  loadingText,
  disabled,
  children,
  ...rest
}) => (
  <Button disabled={disabled || loading} aria-busy={loading} {...rest}>
    {loading && <Loader2 size={14} aria-hidden="true" />}
    {loading && loadingText ? loadingText : children}
  </Button>
);

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, id, style, ...rest }, ref) => {
    const autoId = useId();
    const inputId = id || autoId;
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        {label && (
          <label htmlFor={inputId} style={{ fontSize: 12, fontWeight: 600, color: 'var(--viq-text-secondary)' }}>
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          aria-invalid={Boolean(error)}
          style={{
            width: '100%',
            padding: '9px 12px',
            borderRadius: 'var(--viq-radius-md)',
            border: `1px solid ${error ? 'var(--viq-danger)' : 'var(--viq-border-strong)'}`,
            background: 'var(--viq-bg-canvas)',
            color: 'var(--viq-text-primary)',
            fontFamily: 'var(--viq-font-sans)',
            fontSize: 13.5,
            ...style,
          }}
          {...rest}
        />
        {error && (
          <span role="alert" style={{ fontSize: 11.5, color: 'var(--viq-danger-text)' }}>
            {error}
          </span>
        )}
      </div>
    );
  }
);
Input.displayName = 'Input';

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, error, id, style, ...rest }, ref) => {
    const autoId = useId();
    const areaId = id || autoId;
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        {label && (
          <label htmlFor={areaId} style={{ fontSize: 12, fontWeight: 600, color: 'var(--viq-text-secondary)' }}>
            {label}
          </label>
        )}
        <textarea
          ref={ref}
          id={areaId}
          aria-invalid={Boolean(error)}
          style={{
            width: '100%',
            padding: '9px 12px',
            borderRadius: 'var(--viq-radius-md)',
            border: `1px solid ${error ? 'var(--viq-danger)' : 'var(--viq-border-strong)'}`,
            background: 'var(--viq-bg-canvas)',
            color: 'var(--viq-text-primary)',
            fontFamily: 'var(--viq-font-sans)',
            fontSize: 13.5,
            ...style,
          }}
          {...rest}
        />
        {error && <span role="alert" style={{ fontSize: 11.5, color: 'var(--viq-danger-text)' }}>{error}</span>}
      </div>
    );
  }
);
Textarea.displayName = 'Textarea';

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  options: SelectOption[];
}

export const Select: React.FC<SelectProps> = ({ label, options, id, style, ...rest }) => {
  const autoId = useId();
  const selId = id || autoId;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
      {label && (
        <label htmlFor={selId} style={{ fontSize: 12, fontWeight: 600, color: 'var(--viq-text-secondary)' }}>
          {label}
        </label>
      )}
      <select
        id={selId}
        style={{
          width: '100%',
          padding: '8px 12px',
          borderRadius: 'var(--viq-radius-md)',
          border: '1px solid var(--viq-border-strong)',
          background: 'var(--viq-bg-canvas)',
          color: 'var(--viq-text-primary)',
          fontFamily: 'var(--viq-font-sans)',
          fontSize: 13,
          ...style,
        }}
        {...rest}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
};

export const Checkbox: React.FC<{
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}> = ({ label, checked, onChange, disabled }) => (
  <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: disabled ? 'not-allowed' : 'pointer' }}>
    <input
      type="checkbox"
      checked={checked}
      disabled={disabled}
      onChange={(e) => onChange(e.target.checked)}
    />
    <span>{label}</span>
  </label>
);

export const RadioGroup: React.FC<{
  name: string;
  label: string;
  value: string;
  options: SelectOption[];
  onChange: (val: string) => void;
}> = ({ name, label, value, options, onChange }) => (
  <fieldset style={{ border: 'none', padding: 0, margin: 0 }}>
    <legend style={{ fontSize: 12, fontWeight: 600, color: 'var(--viq-text-secondary)', marginBottom: 6 }}>
      {label}
    </legend>
    <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
      {options.map((opt) => (
        <label key={opt.value} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
          <input
            type="radio"
            name={name}
            value={opt.value}
            checked={value === opt.value}
            onChange={() => onChange(opt.value)}
          />
          <span>{opt.label}</span>
        </label>
      ))}
    </div>
  </fieldset>
);

export const SearchInput: React.FC<{
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
}> = ({ value, onChange, placeholder = 'Search...', label = 'Search' }) => (
  <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
    <Search size={14} aria-hidden="true" style={{ position: 'absolute', left: 10, color: 'var(--viq-text-muted)' }} />
    <input
      type="search"
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      style={{
        width: '100%',
        padding: '8px 12px 8px 32px',
        borderRadius: 'var(--viq-radius-md)',
        border: '1px solid var(--viq-border-strong)',
        background: 'var(--viq-bg-canvas)',
        color: 'var(--viq-text-primary)',
        fontFamily: 'var(--viq-font-sans)',
        fontSize: 13,
      }}
    />
  </div>
);

export type SemanticTone = 'neutral' | 'accent' | 'ok' | 'warn' | 'danger' | 'info';

const TONE_MAP: Record<SemanticTone, { bg: string; fg: string }> = {
  neutral: { bg: 'var(--viq-bg-surface-2)', fg: 'var(--viq-text-secondary)' },
  accent: { bg: 'var(--viq-accent-soft)', fg: 'var(--viq-accent-text)' },
  ok: { bg: 'var(--viq-ok-soft)', fg: 'var(--viq-ok-text)' },
  warn: { bg: 'var(--viq-warn-soft)', fg: 'var(--viq-warn-text)' },
  danger: { bg: 'var(--viq-danger-soft)', fg: 'var(--viq-danger-text)' },
  info: { bg: 'var(--viq-info-soft)', fg: 'var(--viq-info-text)' },
};

export const Badge: React.FC<{
  tone?: SemanticTone;
  children: React.ReactNode;
  className?: string;
}> = ({ tone = 'neutral', children, className }) => (
  <span
    className={className}
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 5,
      padding: '3px 9px',
      borderRadius: 'var(--viq-radius-pill)',
      fontSize: 11.5,
      fontWeight: 600,
      background: TONE_MAP[tone].bg,
      color: TONE_MAP[tone].fg,
      fontVariantNumeric: 'tabular-nums',
    }}
  >
    {children}
  </span>
);

export const StatusIndicator: React.FC<{
  tone: SemanticTone;
  label: string;
}> = ({ tone, label }) => {
  const dotColor =
    tone === 'ok'
      ? 'var(--viq-ok)'
      : tone === 'warn'
      ? 'var(--viq-warn)'
      : tone === 'danger'
      ? 'var(--viq-danger)'
      : tone === 'info'
      ? 'var(--viq-info)'
      : 'var(--viq-accent)';
  return (
    <Badge tone={tone}>
      <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: '50%', background: dotColor }} />
      <span>{label}</span>
    </Badge>
  );
};

export const Surface: React.FC<
  React.HTMLAttributes<HTMLDivElement> & { elevated?: boolean }
> = ({ elevated = false, style, children, ...rest }) => (
  <div
    style={{
      background: elevated ? 'var(--viq-bg-surface-2)' : 'var(--viq-bg-surface)',
      border: `1px solid ${elevated ? 'var(--viq-border-strong)' : 'var(--viq-border-subtle)'}`,
      borderRadius: 'var(--viq-radius-lg)',
      padding: 18,
      ...style,
    }}
    {...rest}
  >
    {children}
  </div>
);

export const Card = Surface;

export const Separator: React.FC<{ vertical?: boolean }> = ({ vertical = false }) => (
  <div
    role="separator"
    aria-orientation={vertical ? 'vertical' : 'horizontal'}
    style={{
      background: 'var(--viq-border-subtle)',
      width: vertical ? 1 : '100%',
      height: vertical ? '100%' : 1,
    }}
  />
);

export const Tooltip: React.FC<{ text: string; children: React.ReactNode }> = ({ text, children }) => (
  <span title={text} style={{ display: 'inline-flex', alignItems: 'center' }}>
    {children}
  </span>
);

export const Tabs: React.FC<{
  items: { id: string; label: string }[];
  activeId: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
}> = ({ items, activeId, onChange, ariaLabel = 'View tabs' }) => (
  <div role="tablist" aria-label={ariaLabel} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
    {items.map((item) => {
      const active = item.id === activeId;
      return (
        <Button
          key={item.id}
          role="tab"
          aria-selected={active}
          variant={active ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => onChange(item.id)}
        >
          {item.label}
        </Button>
      );
    })}
  </div>
);

export const DropdownMenu: React.FC<{
  label: string;
  items: { id: string; label: string; onSelect: () => void }[];
}> = ({ label, items }) => {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ position: 'relative', display: 'inline-block' }}>
      <Button size="sm" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)}>
        {label} ▾
      </Button>
      {open && (
        <div
          role="menu"
          style={{
            position: 'absolute',
            right: 0,
            top: 'calc(100% + 4px)',
            minWidth: 170,
            background: 'var(--viq-bg-surface)',
            border: '1px solid var(--viq-border-strong)',
            borderRadius: 'var(--viq-radius-md)',
            boxShadow: 'var(--viq-shadow-elev)',
            padding: 4,
            zIndex: 30,
          }}
        >
          {items.map((item) => (
            <button
              key={item.id}
              role="menuitem"
              type="button"
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
              style={{
                display: 'block',
                width: '100%',
                textAlign: 'left',
                padding: '7px 10px',
                border: 'none',
                borderRadius: 'var(--viq-radius-sm)',
                background: 'transparent',
                color: 'var(--viq-text-primary)',
                fontFamily: 'var(--viq-font-sans)',
                fontSize: 12.5,
                cursor: 'pointer',
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export const Skeleton: React.FC<{ width?: string | number; height?: number }> = ({
  width = '100%',
  height = 16,
}) => (
  <div
    aria-hidden="true"
    style={{
      width,
      height,
      borderRadius: 'var(--viq-radius-sm)',
      background: 'var(--viq-bg-surface-2)',
    }}
  />
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <Surface style={{ textAlign: 'center', padding: 28 }}>
    <div style={{ fontWeight: 700, fontSize: 15, color: 'var(--viq-text-primary)' }}>{title}</div>
    <p style={{ fontSize: 13, color: 'var(--viq-text-secondary)', margin: '6px 0 14px' }}>{description}</p>
    {action}
  </Surface>
);

export const ErrorState: React.FC<{
  title?: string;
  message: string;
  onRetry?: () => void;
}> = ({ title = 'Unable to load data', message, onRetry }) => (
  <Surface role="alert" style={{ borderColor: 'var(--viq-danger)', background: 'var(--viq-danger-soft)' }}>
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, color: 'var(--viq-danger-text)' }}>
      <AlertTriangle size={16} aria-hidden="true" />
      <span>{title}</span>
    </div>
    <p style={{ fontSize: 13, color: 'var(--viq-text-primary)', margin: '6px 0 12px' }}>{message}</p>
    {onRetry && (
      <Button size="sm" onClick={onRetry}>
        Retry
      </Button>
    )}
  </Surface>
);

export const ConnectivityBanner: React.FC<{
  connected: boolean;
  staleLabel?: string;
  onRetry?: () => void;
}> = ({ connected, staleLabel, onRetry }) => {
  if (connected) return null;
  return (
    <div
      role="status"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 10,
        padding: '7px 12px',
        borderRadius: 'var(--viq-radius-md)',
        background: 'var(--viq-bg-surface)',
        border: '1px solid var(--viq-border-subtle)',
        borderLeft: '3px solid var(--viq-warn)',
        color: 'var(--viq-text-secondary)',
        fontSize: 12.5,
        fontWeight: 500,
      }}
    >
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
        <WifiOff size={14} aria-hidden="true" style={{ color: 'var(--viq-warn-text)' }} />
        <span>Live socket offline{staleLabel ? ` · ${staleLabel}` : ''}</span>
      </span>
      {onRetry && (
        <Button size="sm" variant="ghost" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
};

export const Breadcrumb: React.FC<{ items: string[] }> = ({ items }) => (
  <nav aria-label="Breadcrumb" style={{ fontSize: 12, color: 'var(--viq-text-secondary)', display: 'flex', gap: 6 }}>
    {items.map((item, idx) => (
      <React.Fragment key={item}>
        {idx > 0 && <span aria-hidden="true">/</span>}
        <span style={{ color: idx === items.length - 1 ? 'var(--viq-text-primary)' : undefined, fontWeight: idx === items.length - 1 ? 600 : 400 }}>
          {item}
        </span>
      </React.Fragment>
    ))}
  </nav>
);

export const PageHeader: React.FC<{
  title: string;
  subtitle?: string;
  breadcrumbs?: string[];
  actions?: React.ReactNode;
}> = ({ title, subtitle, breadcrumbs, actions }) => (
  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', gap: 16, flexWrap: 'wrap', marginBottom: 20 }}>
    <div>
      {breadcrumbs && <Breadcrumb items={breadcrumbs} />}
      <h1
        style={{
          margin: breadcrumbs ? '4px 0 0' : 0,
          fontSize: 'clamp(22px, 2.1vw, 26px)',
          lineHeight: 1.2,
          fontWeight: 700,
          letterSpacing: '-0.025em',
          color: 'var(--viq-text-primary)',
        }}
      >
        {title}
      </h1>
      {subtitle && <div style={{ fontSize: 13.5, lineHeight: 1.45, color: 'var(--viq-text-secondary)', marginTop: 4 }}>{subtitle}</div>}
    </div>
    {actions && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{actions}</div>}
  </div>
);

export const Pagination: React.FC<{
  page: number;
  totalPages: number;
  onPageChange: (next: number) => void;
}> = ({ page, totalPages, onPageChange }) => (
  <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5 }}>
    <IconButton label="Previous page" size="sm" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
      <ChevronLeft size={14} />
    </IconButton>
    <span className="viq-tabular" style={{ color: 'var(--viq-text-secondary)' }}>
      Page {page} of {Math.max(1, totalPages)}
    </span>
    <IconButton label="Next page" size="sm" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)}>
      <ChevronRight size={14} />
    </IconButton>
  </div>
);

export const ToastRegion: React.FC<{ message: string | null; tone?: SemanticTone }> = ({
  message,
  tone = 'accent',
}) => {
  if (!message) return null;
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        padding: '10px 14px',
        borderRadius: 'var(--viq-radius-md)',
        background: TONE_MAP[tone].bg,
        color: TONE_MAP[tone].fg,
        border: '1px solid var(--viq-border-strong)',
        fontSize: 13,
        fontWeight: 600,
      }}
    >
      {message}
    </div>
  );
};
