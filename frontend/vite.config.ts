import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    // Docker Desktop + bind mount de Windows: el watcher nativo no siempre
    // recibe eventos, así que forzamos polling para HMR confiable.
    watch: { usePolling: true, interval: 300 },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test-setup.ts'],
  },
});
