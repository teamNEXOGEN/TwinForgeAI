import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev server proxies /api and /ws to the backend (or mock server) on :8000,
// so the browser never needs CORS and the same code works in both modes.
const target = process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:8000';

let lastRefusedLog = 0;

function attachProxyHandlers(proxy, isWs = false) {
  proxy.on('error', (err, _req, res) => {
    const code = err?.code || '';
    // Browser tab close / backend reload causes expected socket resets.
    if (code === 'ECONNRESET' || code === 'EPIPE') return;
    if (code === 'ECONNREFUSED') {
      const now = Date.now();
      if (now - lastRefusedLog > 10000) {
        lastRefusedLog = now;
        console.warn(`[vite proxy] waiting for backend at ${target} (start with: make backend-aiml)`);
      }
      if (!isWs && res && typeof res.writeHead === 'function' && !res.headersSent) {
        res.writeHead(503, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'Backend starting or unavailable' }));
      }
      return;
    }
    console.warn(`[vite proxy] ${err.message}`);
  });

  if (isWs) {
    proxy.on('proxyReqWs', (_proxyReq, _req, socket) => {
      socket.on('error', (err) => {
        if (err?.code !== 'ECONNRESET' && err?.code !== 'EPIPE') {
          console.warn(`[vite ws] ${err.message}`);
        }
      });
    });
  }
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target,
        changeOrigin: true,
        configure: (proxy) => attachProxyHandlers(proxy, false),
      },
      '/ws': {
        target: target.replace(/^http/, 'ws'),
        ws: true,
        configure: (proxy) => attachProxyHandlers(proxy, true),
      },
    },
  },
});
