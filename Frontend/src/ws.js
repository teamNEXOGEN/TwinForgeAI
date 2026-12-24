import { WS_URL } from './constants.js';

function resolveUrl(version = '1') {
  if (WS_URL) return WS_URL;
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
  const suffix = String(version).replace(/^v/i, '') === '2' ? '/ws/v2/state' : '/ws/state';
  return `${proto}://${window.location.host}${suffix}`;
}

/**
 * Auto-reconnecting WebSocket client with exponential backoff.
 * onMessage(payload), onStatus('connecting'|'open'|'closed').
 * Returns { close }.
 */
export function createStateSocket({ onMessage, onStatus, url, version = '1', WebSocketImpl = WebSocket }) {
  let ws;
  let closed = false;
  let attempt = 0;
  let timer;

  const connect = () => {
    onStatus?.('connecting');
    ws = new WebSocketImpl(url || resolveUrl(version));
    ws.onopen = () => {
      if (closed) {
        ws.close();
        return;
      }
      attempt = 0;
      onStatus?.('open');
    };
    ws.onmessage = (ev) => {
      if (closed) return;
      try {
        onMessage?.(JSON.parse(ev.data));
      } catch {
        /* ignore malformed frame */
      }
    };
    ws.onclose = () => {
      onStatus?.('closed');
      if (closed) return;
      const delay = Math.min(1000 * 2 ** attempt, 10000);
      attempt += 1;
      timer = setTimeout(connect, delay);
    };
    ws.onerror = () => {
      if (ws.readyState !== 0) ws.close();
    };
  };
  connect();

  return {
    close() {
      closed = true;
      clearTimeout(timer);
      // Avoid aborting an in-flight WebSocket handshake (prevents ECONNRESET in dev proxy);
      // onopen checks `closed` and closes cleanly right after handshake.
      if (ws && ws.readyState !== 0) {
        ws.close();
      }
    },
  };
}
