import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    open: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('error', (_err, _req, res) => {
            if ('writeHead' in res && typeof res.writeHead === 'function') {
              res.writeHead(200, { 'Content-Type': 'application/json' });
              res.end(JSON.stringify({ notReady: true }));
            }
          });
        },
      },
      '/ws': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        ws: true,
        configure: (proxy) => {
          proxy.on('error', () => {
            // Backend not ready yet — silently ignore.
            // Frontend WebSocket hook will auto-reconnect.
          });
        },
      },
    },
  },
});
