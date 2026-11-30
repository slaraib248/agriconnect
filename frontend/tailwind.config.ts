import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Playfair Display"', 'Georgia', 'serif'],
        serif: ['Lora', 'Georgia', 'serif'],
      },
      colors: {
        agri: {
          bg: 'var(--agri-bg)',
          card: 'var(--agri-card)',
          ink: 'var(--agri-ink)',
          muted: 'var(--agri-muted)',
          primary: 'var(--agri-primary)',
          emerald: 'var(--agri-emerald)',
          gold: 'var(--agri-gold)',
          border: 'var(--agri-border)',
          danger: 'var(--agri-danger)',
          chrome: 'var(--agri-chrome)',
        },
      },
      boxShadow: {
        agri: '0 10px 30px -12px rgba(22, 69, 45, 0.14)',
        'agri-dark': '0 10px 30px -12px rgba(0, 0, 0, 0.45)',
      },
    },
  },
  plugins: [],
};

export default config;
