import React from 'react';
import * as RadixDialog from '@radix-ui/react-dialog';
import { X } from 'lucide-react';
import { Button, IconButton } from './primitives';

const OVERLAY_STYLE: React.CSSProperties = {
  position: 'fixed',
  inset: 0,
  background: 'rgba(0, 0, 0, 0.6)',
  zIndex: 40,
};

export interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  dismissible?: boolean;
  maxWidth?: number;
}

/**
 * Accessible modal dialog powered by Radix UI Dialog.
 * Provides focus trapping, focus restoration, Escape dismissal, and scroll lock.
 */
export const Dialog: React.FC<DialogProps> = ({
  open,
  onOpenChange,
  title,
  description,
  children,
  dismissible = true,
  maxWidth = 460,
}) => (
  <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
    <RadixDialog.Portal>
      <RadixDialog.Overlay style={OVERLAY_STYLE} />
      <RadixDialog.Content
        aria-describedby={description ? undefined : undefined}
        onEscapeKeyDown={(e) => {
          if (!dismissible) e.preventDefault();
        }}
        onPointerDownOutside={(e) => {
          if (!dismissible) e.preventDefault();
        }}
        style={{
          position: 'fixed',
          top: '50%',
          left: '50%',
          transform: 'translate(-50%, -50%)',
          width: `min(${maxWidth}px, 92vw)`,
          maxHeight: '88vh',
          overflowY: 'auto',
          background: 'var(--viq-bg-surface)',
          color: 'var(--viq-text-primary)',
          border: '1px solid var(--viq-border-strong)',
          borderRadius: 'var(--viq-radius-lg)',
          padding: 22,
          boxShadow: 'var(--viq-shadow-elev)',
          zIndex: 50,
          fontFamily: 'var(--viq-font-sans)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <RadixDialog.Title style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>
            {title}
          </RadixDialog.Title>
          {dismissible && (
            <RadixDialog.Close asChild>
              <IconButton label={`Close ${title}`} size="sm" variant="ghost">
                <X size={15} />
              </IconButton>
            </RadixDialog.Close>
          )}
        </div>
        {description && (
          <RadixDialog.Description style={{ margin: '0 0 14px', fontSize: 13, color: 'var(--viq-text-secondary)' }}>
            {description}
          </RadixDialog.Description>
        )}
        {children}
      </RadixDialog.Content>
    </RadixDialog.Portal>
  </RadixDialog.Root>
);

export interface AlertDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  confirmLabel: string;
  cancelLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
}

/**
 * Accessible confirmation dialog replacing window.confirm / window.prompt.
 * Prevents accidental outside-click dismissal for consequential operations.
 */
export const AlertDialog: React.FC<AlertDialogProps> = ({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel = 'Cancel',
  destructive = false,
  onConfirm,
}) => (
  <Dialog
    open={open}
    onOpenChange={onOpenChange}
    title={title}
    description={description}
    dismissible={false}
    maxWidth={420}
  >
    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 12 }}>
      <Button variant="secondary" onClick={() => onOpenChange(false)}>
        {cancelLabel}
      </Button>
      <Button
        variant={destructive ? 'danger' : 'primary'}
        onClick={() => {
          onConfirm();
          onOpenChange(false);
        }}
      >
        {confirmLabel}
      </Button>
    </div>
  </Dialog>
);

export interface DrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: React.ReactNode;
}

/**
 * Accessible slide-over detail drawer with focus trapping, restoration, and Escape dismissal.
 */
export const Drawer: React.FC<DrawerProps> = ({
  open,
  onOpenChange,
  title,
  description,
  children,
}) => (
  <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
    <RadixDialog.Portal>
      <RadixDialog.Overlay style={OVERLAY_STYLE} />
      <RadixDialog.Content
        style={{
          position: 'fixed',
          top: 0,
          right: 0,
          bottom: 0,
          width: 'min(420px, 100vw)',
          overflowY: 'auto',
          background: 'var(--viq-bg-surface)',
          color: 'var(--viq-text-primary)',
          borderLeft: '1px solid var(--viq-border-strong)',
          padding: 20,
          boxShadow: 'var(--viq-shadow-elev)',
          zIndex: 50,
          fontFamily: 'var(--viq-font-sans)',
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <RadixDialog.Title style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>
            {title}
          </RadixDialog.Title>
          <RadixDialog.Close asChild>
            <IconButton label={`Close ${title}`} size="sm" variant="secondary">
              <X size={15} />
            </IconButton>
          </RadixDialog.Close>
        </div>
        {description && (
          <RadixDialog.Description style={{ margin: 0, fontSize: 12.5, color: 'var(--viq-text-secondary)' }}>
            {description}
          </RadixDialog.Description>
        )}
        {children}
      </RadixDialog.Content>
    </RadixDialog.Portal>
  </RadixDialog.Root>
);
