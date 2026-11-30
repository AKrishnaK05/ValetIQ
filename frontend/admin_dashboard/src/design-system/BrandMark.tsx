import React from 'react';

export type BrandVariant = 'primary' | 'command' | 'guest' | 'crew' | 'monochrome' | 'print';

interface BrandMarkProps {
  variant?: BrandVariant;
  size?: number;
  className?: string;
}

const VARIANT_COLORS: Record<BrandVariant, { bg: string; fg: string; stroke?: string }> = {
  primary: { bg: '#4F46E5', fg: '#FFFFFF' },
  command: { bg: '#4F46E5', fg: '#FFFFFF' },
  guest: { bg: '#D4B483', fg: '#141008' },
  crew: { bg: '#22C55E', fg: '#052E16' },
  monochrome: { bg: 'transparent', fg: 'currentColor', stroke: 'currentColor' },
  print: { bg: '#000000', fg: '#FFFFFF' },
};

/**
 * Original geometric ValetIQ trajectory brand mark.
 * Communicates movement, converging lanes, and intelligent coordination.
 */
export const BrandMark: React.FC<BrandMarkProps> = ({
  variant = 'primary',
  size = 28,
  className,
}) => {
  const colors = VARIANT_COLORS[variant];
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect
        x={variant === 'monochrome' ? 1 : 0}
        y={variant === 'monochrome' ? 1 : 0}
        width={variant === 'monochrome' ? 26 : 28}
        height={variant === 'monochrome' ? 26 : 28}
        rx="7"
        fill={colors.bg}
        stroke={colors.stroke}
        strokeWidth={variant === 'monochrome' ? 1.75 : undefined}
      />
      <path
        d="M7.5 8.5L14 19.5L20.5 8.5"
        stroke={colors.fg}
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M14 6.5V13"
        stroke={colors.fg}
        strokeWidth="2"
        strokeLinecap="round"
        opacity="0.65"
      />
      <circle cx="14" cy="19.5" r="2" fill={colors.fg} />
    </svg>
  );
};

interface BrandLockupProps {
  product?: 'Command' | 'Guest' | 'Crew';
  variant?: BrandVariant;
  size?: number;
}

export const BrandLockup: React.FC<BrandLockupProps> = ({
  product,
  variant = 'command',
  size = 26,
}) => (
  <span
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 10,
      fontWeight: 700,
      fontSize: 15,
      letterSpacing: '-0.02em',
      color: 'var(--viq-text-primary, inherit)',
    }}
  >
    <BrandMark variant={variant} size={size} />
    <span>
      ValetIQ
      {product && (
        <span
          style={{
            marginLeft: 5,
            fontWeight: 500,
            fontSize: 12.5,
            color: 'var(--viq-text-secondary, currentColor)',
          }}
        >
          {product}
        </span>
      )}
    </span>
  </span>
);
