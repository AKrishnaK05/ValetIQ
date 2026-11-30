import React from 'react';

export const GuestBrandMark: React.FC<{ size?: number; monochrome?: boolean }> = ({
  size = 24,
  monochrome = false,
}) => (
  <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
    <rect
      x={monochrome ? 1 : 0}
      y={monochrome ? 1 : 0}
      width={monochrome ? 26 : 28}
      height={monochrome ? 26 : 28}
      rx="7"
      fill={monochrome ? 'transparent' : 'var(--viq-guest-accent, #D4B483)'}
      stroke={monochrome ? 'currentColor' : undefined}
      strokeWidth={monochrome ? 1.75 : undefined}
    />
    <path
      d="M7.5 8.5L14 19.5L20.5 8.5"
      stroke={monochrome ? 'currentColor' : 'var(--viq-guest-on-accent, #141008)'}
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <path
      d="M14 6.5V13"
      stroke={monochrome ? 'currentColor' : 'var(--viq-guest-on-accent, #141008)'}
      strokeWidth="2"
      strokeLinecap="round"
      opacity="0.6"
    />
    <circle
      cx="14"
      cy="19.5"
      r="2"
      fill={monochrome ? 'currentColor' : 'var(--viq-guest-on-accent, #141008)'}
    />
  </svg>
);
