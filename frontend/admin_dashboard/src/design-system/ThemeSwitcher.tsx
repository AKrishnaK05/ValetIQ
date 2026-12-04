import React from 'react';
import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react';
import { useTheme, type ThemePreference } from './ThemeProvider';

const OPTIONS: { id: ThemePreference; label: string; Icon: LucideIcon }[] = [
  { id: 'dark', label: 'Dark', Icon: Moon },
  { id: 'light', label: 'Light', Icon: Sun },
  { id: 'system', label: 'System', Icon: Monitor },
];

export const ThemeSwitcher: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { preference, setTheme } = useTheme();

  return (
    <div
      role="group"
      aria-label="Theme preference"
      style={{
        display: 'inline-flex',
        gap: 2,
        padding: 3,
        borderRadius: 'var(--viq-radius-md)',
        background: 'var(--viq-bg-surface-2)',
        border: '1px solid var(--viq-border-subtle)',
      }}
    >
      {OPTIONS.map(({ id, label, Icon }) => {
        const active = preference === id;
        return (
          <button
            key={id}
            type="button"
            aria-pressed={active}
            aria-label={`Switch to ${label} theme`}
            title={`${label} theme`}
            onClick={() => setTheme(id)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 5,
              padding: compact ? '5px 7px' : '5px 9px',
              borderRadius: 'var(--viq-radius-sm)',
              border: active ? '1px solid var(--viq-border-subtle)' : '1px solid transparent',
              background: active ? 'var(--viq-bg-surface)' : 'transparent',
              color: active ? 'var(--viq-text-primary)' : 'var(--viq-text-secondary)',
              fontFamily: 'var(--viq-font-sans)',
              fontSize: 12,
              fontWeight: active ? 600 : 500,
              cursor: 'pointer',
            }}
          >
            <Icon size={13} />
            {!compact && <span>{label}</span>}
          </button>
        );
      })}
    </div>
  );
};
