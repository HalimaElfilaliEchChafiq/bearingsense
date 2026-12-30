import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

const api = process.env.BEARINGSENSE_API ?? 'http://127.0.0.1:8380';

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5473, strictPort: true, proxy: { '/api': { target: api, ws: true } } },
  preview: { port: 5473, strictPort: true, proxy: { '/api': { target: api, ws: true } } },
  build: { target: 'es2023', sourcemap: false },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test-setup.ts'],
  },
});
