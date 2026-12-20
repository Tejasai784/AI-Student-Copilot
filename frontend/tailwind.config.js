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
          DEFAULT: 'rgb(var(--rgb-ink) / <alpha-value>)',
          muted: 'rgb(var(--rgb-ink-muted) / <alpha-value>)',
        },
        canvas: {
          DEFAULT: 'rgb(var(--rgb-canvas) / <alpha-value>)',
        },
        surface: {
          DEFAULT: 'rgb(var(--rgb-surface) / <alpha-value>)',
          muted: 'rgb(var(--rgb-surface-muted) / <alpha-value>)',
        },
        border: {
          DEFAULT: 'rgb(var(--rgb-border) / <alpha-value>)',
        },
        focus: {
          DEFAULT: 'rgb(var(--rgb-focus) / <alpha-value>)',
          hover: 'rgb(var(--rgb-focus-hover) / <alpha-value>)',
        },
        spark: {
          DEFAULT: 'rgb(var(--rgb-spark) / <alpha-value>)',
          amber: 'rgb(var(--rgb-spark) / <alpha-value>)',
        },
        weak: {
          DEFAULT: 'rgb(var(--rgb-weak) / <alpha-value>)',
          rose: 'rgb(var(--rgb-weak) / <alpha-value>)',
        },
        good: {
          DEFAULT: 'rgb(var(--rgb-good) / <alpha-value>)',
          leaf: 'rgb(var(--rgb-good) / <alpha-value>)',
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
