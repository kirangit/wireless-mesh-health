/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        accent: '#1a7de8',
        surface: '#fafaf9',
        border: '#e5e5e4',
        'text-primary': '#1a1a1a',
        'text-secondary': '#57534e',
        'text-muted': '#78716c',
        'text-hint': '#a8a29e',
        'green-tick': '#16a34a',
        'red-expander': '#dc2626',
      },
      fontFamily: {
        sans: ['-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
