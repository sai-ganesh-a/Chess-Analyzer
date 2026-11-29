/** @type {import('tailwindcss').Config} */
module.exports = {
  // Disable Preflight so Tailwind's CSS resets do not collide with Bootstrap
  corePlugins: {
    preflight: false,
  },
  content: [
    "./app/templates/**/*.html",
    "./app/static/js/**/*.js"
  ],
  darkMode: ['selector', '[data-bs-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        chess: {
          darkest: '#0a0e17',
          dark: '#0f1420',
          surface: '#161d2d',
          card: '#1e2638',
          border: 'rgba(255, 255, 255, 0.08)',
          green: '#769656',
          'green-light': '#81b64c',
          accent: '#4f46e5',
        }
      },
      fontFamily: {
        sans: ['"Segoe UI"', 'system-ui', '-apple-system', 'sans-serif'],
      }
    },
  },
  plugins: [],
}

