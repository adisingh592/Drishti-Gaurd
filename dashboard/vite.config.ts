import { defineConfig } from 'vite'
import path from 'path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

// Two separate backends share the /api prefix: upload-api (Phase 0's
// upload/analyze endpoints) and events-service (the real pipeline's
// events/cameras/stats + WebSocket). The more specific paths are registered
// first so they're matched before the generic '/api' catch-all below.
const eventsServiceTarget = process.env.VITE_EVENTS_API_PROXY_TARGET || 'http://127.0.0.1:8081';

export default defineConfig({
  server: {
    proxy: {
      '/api/events': { target: eventsServiceTarget, changeOrigin: true },
      '/api/cameras': { target: eventsServiceTarget, changeOrigin: true },
      '/api/stats': { target: eventsServiceTarget, changeOrigin: true },
      '/ws': { target: eventsServiceTarget, changeOrigin: true, ws: true },
      '/api': {
        // Defaults to localhost for native dev; docker-compose overrides this
        // to the inference-worker service name so the proxy works across containers.
        target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  plugins: [
    // The React and Tailwind plugins are both required for Make, even if
    // Tailwind is not being actively used – do not remove them
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      // Alias @ to the src directory
      '@': path.resolve(__dirname, './src'),
    },
  },

  // File types to support raw imports. Never add .css, .tsx, or .ts files to this.
  assetsInclude: ['**/*.svg', '**/*.csv'],
})
