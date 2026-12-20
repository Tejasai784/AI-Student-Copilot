/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        ink: {
          DEFAULT: 'var(--color-ink)',
          muted: 'var(--color-ink-muted)',
        },
        canvas: {
          DEFAULT: 'var(--color-canvas)',
        },
        surface: {
          DEFAULT: 'var(--color-surface)',
          muted: 'var(--color-surface-muted)',
        },
        border: {
          DEFAULT: 'var(--color-border)',
        },
        focus: {
          DEFAULT: 'var(--color-focus)',
          hover: 'var(--color-focus-hover)',
        },
        spark: {
          DEFAULT: 'var(--color-spark)',
          amber: 'var(--color-spark)',
        },
        weak: {
          DEFAULT: 'var(--color-weak)',
          rose: 'var(--color-weak)',
        },
        good: {
          DEFAULT: 'var(--color-good)',
          leaf: 'var(--color-good)',
        },
      },
      fontFamily: {
        heading: ['"Bricolage Grotesque"', 'sans-serif'],
        sans: ['Figtree', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      borderRadius: {
        '3xl': '24px',
        '2xl': '18px',
        'xl': '12px',
        'lg': '8px',
      },
      maxWidth: {
        'reading': '760px',
      },
    },
  },
  plugins: [],
}
