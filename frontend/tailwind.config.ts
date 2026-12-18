import type { Config } from 'tailwindcss';

const rgbVar = (name: string) => `rgb(var(--rf-${name}) / <alpha-value>)`;

export default {
  darkMode: ['class'],
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ["'Plus Jakarta Sans'", "'Inter'", 'system-ui', 'sans-serif'],
        display: ["'Instrument Serif'", 'Georgia', 'serif'],
        mono: ["'JetBrains Mono'", 'ui-monospace', 'monospace'],
      },
      colors: {
        canvas: rgbVar('bg-canvas-rgb'),
        surface: rgbVar('bg-surface-rgb'),
        elevated: rgbVar('bg-elevated-rgb'),
        'border-subtle': rgbVar('border-subtle-rgb'),
        'border-strong': rgbVar('border-strong-rgb'),
        'text-primary': rgbVar('text-primary-rgb'),
        'text-secondary': rgbVar('text-secondary-rgb'),
        'text-muted': rgbVar('text-muted-rgb'),
        primary: {
          DEFAULT: rgbVar('primary-rgb'),
          soft: rgbVar('primary-soft-rgb'),
          foreground: rgbVar('primary-foreground-rgb'),
        },
        success: {
          DEFAULT: rgbVar('success-rgb'),
          soft: rgbVar('success-soft-rgb'),
        },
        warning: {
          DEFAULT: rgbVar('warning-rgb'),
          soft: rgbVar('warning-soft-rgb'),
        },
        danger: {
          DEFAULT: rgbVar('danger-rgb'),
          soft: rgbVar('danger-soft-rgb'),
        },
        'cold-chain': {
          DEFAULT: rgbVar('cold-chain-rgb'),
          soft: rgbVar('cold-chain-soft-rgb'),
        },
      },
      borderRadius: {
        sm: '6px',
        md: '10px',
        lg: '14px',
        xl: '20px',
      },
      transitionTimingFunction: {
        saas: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
    },
  },
  plugins: [],
} satisfies Config;
