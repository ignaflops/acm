/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        bg: 'rgb(var(--bg) / <alpha-value>)',
        surface: 'rgb(var(--surface) / <alpha-value>)',
        'surface-2': 'rgb(var(--surface-2) / <alpha-value>)',
        border: 'rgb(var(--border) / <alpha-value>)',
        'border-glow': 'rgb(var(--border-glow) / <alpha-value>)',
        text: 'rgb(var(--text) / <alpha-value>)',
        'text-dim': 'rgb(var(--text-dim) / <alpha-value>)',
        'text-subtle': 'rgb(var(--text-subtle) / <alpha-value>)',
        accent: {
          blue: '#4d7cff',
          purple: '#8b5cf6',
        },
        status: {
          green: '#10b981',
          amber: '#f59e0b',
          red: '#ef4444',
          cyan: '#06b6d4',
        },
      },
      fontFamily: {
        sans: [
          'Inter',
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'Roboto',
          'sans-serif',
        ],
        mono: [
          'JetBrains Mono',
          'ui-monospace',
          'SF Mono',
          'Menlo',
          'monospace',
        ],
      },
      letterSpacing: {
        kicker: '0.12em',
      },
      borderRadius: {
        xl: '14px',
        '2xl': '16px',
      },
      boxShadow: {
        glow: '0 0 0 1px rgb(var(--border-glow) / 0.6)',
        card: '0 1px 0 0 rgb(255 255 255 / 0.04) inset, 0 0 0 1px rgb(var(--border) / 0.5)',
        elevated:
          '0 1px 0 0 rgb(255 255 255 / 0.06) inset, 0 0 0 1px rgb(var(--border-glow) / 0.8), 0 20px 40px -20px rgb(0 0 0 / 0.5)',
      },
      backgroundImage: {
        'accent-gradient': 'linear-gradient(135deg, #4d7cff 0%, #8b5cf6 100%)',
        'page-bg':
          'radial-gradient(circle at 20% 10%, rgba(77,124,255,0.10), transparent 45%), radial-gradient(circle at 90% 80%, rgba(139,92,246,0.10), transparent 50%)',
      },
      animation: {
        'fade-in': 'fade-in 320ms ease-out',
        'slide-in-right': 'slide-in-right 240ms cubic-bezier(0.16,1,0.3,1)',
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: 0, transform: 'translateY(4px)' },
          '100%': { opacity: 1, transform: 'translateY(0)' },
        },
        'slide-in-right': {
          '0%': { transform: 'translateX(8%)', opacity: 0 },
          '100%': { transform: 'translateX(0)', opacity: 1 },
        },
      },
    },
  },
  plugins: [],
};
