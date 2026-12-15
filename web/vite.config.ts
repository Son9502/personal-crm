import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The built app is served by `crm serve` at http://127.0.0.1:8765/app/.
//
// `npm run dev` (hot reload while working on the UI) runs on :5173 and forwards API
// calls to `crm serve` on :8765. The API rejects requests whose Origin isn't its own,
// so the forwarder presents itself as that origin. Only for development, on this Mac.
const API = 'http://127.0.0.1:8765'
const API_PATHS = ['/session', '/outbox', '/contacts', '/occasions', '/holidays', '/tags',
  '/messages', '/plan', '/status', '/report', '/chats', '/import', '/notes', '/touches',
  '/reminders', '/due', '/preferences', '/export', '/calendar', '/family', '/gifts', '/phone',
  '/time-zones', '/whatsapp']

export default defineConfig({
  base: '/app/',
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: Object.fromEntries(API_PATHS.map((path) => [path, {
      target: API,
      changeOrigin: true,
      configure: (proxy) => {
        proxy.on('proxyReq', (req) => {
          if (req.getHeader('origin')) req.setHeader('origin', API)
        })
      },
    }])),
  },
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
})
