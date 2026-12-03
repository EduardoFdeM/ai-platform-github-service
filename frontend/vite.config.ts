import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// O proxy mantém a SPA e a API na mesma origem no navegador, então não é
// preciso habilitar CORS no Django nem adicionar django-cors-headers.
const API_TARGET = process.env.VITE_API_TARGET ?? 'http://localhost:8000'
const AUTH_TARGET = process.env.VITE_AUTH_SERVICE_URL || API_TARGET
const SYNC_TARGET = process.env.VITE_SYNC_SERVICE_URL || API_TARGET
const INTELLIGENCE_TARGET = process.env.VITE_INTELLIGENCE_SERVICE_URL || API_TARGET

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api/v1/platform': { target: AUTH_TARGET, changeOrigin: true },
      '/api/v1/health/modules': { target: AUTH_TARGET, changeOrigin: true },
      '^/api/v1/repositories/[^/]+/insights': { target: INTELLIGENCE_TARGET, changeOrigin: true },
      '/api': { target: SYNC_TARGET, changeOrigin: true },
      '/webhooks': { target: SYNC_TARGET, changeOrigin: true },
    },
  },
})
