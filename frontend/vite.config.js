import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server is reachable from a phone on the same Wi-Fi (host: true => 0.0.0.0) and proxies ONLY the API paths to the
// local backend, so a phone / HTTPS tunnel needs just ONE origin and the backend itself is never exposed to the network.
const BACKEND = process.env.BACKEND_URL || 'http://127.0.0.1:8000'
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    proxy: { '/api': BACKEND, '/health': BACKEND },
    allowedHosts: true, // lets an HTTPS tunnel hostname (dev only) reach the dev server
  },
})
