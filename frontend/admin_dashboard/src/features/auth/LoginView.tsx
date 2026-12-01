import React, { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { BrandLockup, IconButton, Input, LoadingButton, Surface, ThemeSwitcher } from '../../design-system';

interface LoginViewProps {
  onLogin: (email: string, password: string) => Promise<void>;
  sessionExpired?: boolean;
}

/**
 * Restrained ValetIQ Command login interface.
 * Never prefills demo credentials or logs authentication tokens.
 */
export const LoginView: React.FC<LoginViewProps> = ({ onLogin, sessionExpired = false }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await onLogin(email.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 24,
        background: 'var(--viq-bg-canvas)',
        color: 'var(--viq-text-primary)',
        fontFamily: 'var(--viq-font-sans)',
      }}
    >
      <div style={{ position: 'fixed', top: 18, right: 20 }}>
        <ThemeSwitcher />
      </div>
      <Surface style={{ width: '100%', maxWidth: 400, padding: 28 }}>
        <div style={{ marginBottom: 20 }}>
          <BrandLockup product="Command" variant="command" size={28} />
          <p style={{ margin: '8px 0 0', fontSize: 13, color: 'var(--viq-text-secondary)' }}>
            Sign in with your authorized operator account.
          </p>
        </div>

        {sessionExpired && !error && (
          <div
            role="status"
            style={{
              marginBottom: 14,
              padding: '10px 12px',
              borderRadius: 'var(--viq-radius-md)',
              background: 'var(--viq-warn-soft)',
              color: 'var(--viq-warn-text)',
              fontSize: 12.5,
              fontWeight: 600,
            }}
          >
            Your session expired. Please sign in again.
          </div>
        )}

        {error && (
          <div
            role="alert"
            style={{
              marginBottom: 14,
              padding: '10px 12px',
              borderRadius: 'var(--viq-radius-md)',
              background: 'var(--viq-danger-soft)',
              color: 'var(--viq-danger-text)',
              fontSize: 12.5,
              fontWeight: 600,
            }}
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <Input
            label="Work Email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="operator@venue.com"
            required
          />

          <div style={{ position: 'relative' }}>
            <Input
              label="Password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              required
              style={{ paddingRight: 40 }}
            />
            <IconButton
              type="button"
              label={showPassword ? 'Hide password' : 'Show password'}
              variant="ghost"
              size="sm"
              onClick={() => setShowPassword((s) => !s)}
              style={{ position: 'absolute', right: 4, bottom: 4 }}
            >
              {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
            </IconButton>
          </div>

          <LoadingButton
            type="submit"
            variant="primary"
            loading={submitting}
            loadingText="Signing in..."
            style={{ width: '100%', marginTop: 4 }}
          >
            Sign In
          </LoadingButton>
        </form>
      </Surface>
    </div>
  );
};
