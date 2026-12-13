import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
        changeOrigin: true,
      },
      '/monitor': { target: 'http://localhost:8000', changeOrigin: true },
      '/train':   { target: 'http://localhost:8000', changeOrigin: true },
      '/collect': { target: 'http://localhost:8000', changeOrigin: true },
      '/status':  { target: 'http://localhost:8000', changeOrigin: true },
      '/logs':    { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
