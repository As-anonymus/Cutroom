import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import path from 'node:path'
export default defineConfig({ plugins: [react(), tailwind()], resolve: { alias: { '@shared': path.resolve(import.meta.dirname, '../shared') } }, build: { chunkSizeWarningLimit: 900, assetsInlineLimit: 0 },
  server: { port: 5173, fs: { allow: ['..'] }, proxy: { '/api': { target: 'http://localhost:8787', ws: true } } }, test: { include: ['src/**/*.test.ts'] } })
