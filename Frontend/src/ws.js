import { API_URL, WS_URL } from './constants.js';
import { getClientSessionId } from './api.js';

function resolveUrl(version = '1') {
  const path = String(version).replace(/^v/i, '') === '2' ? '/ws/v2/state' : '/ws/state';
  let base;
  if (WS_URL) {
    if (/\/ws(\/v2)?\/state$/i.test(WS_URL)) {
      base = WS_URL.replace(/\/ws(\/v2)?\/state$/i, path);
    } else {
      base = `${WS_URL}${path}`;
    }
  } else if (API_URL && /^https?:\/\//i.test(API_URL)) {
    base = `${API_URL.replace(/^http/i, 'ws')}${path}`;
  } else {
    base = `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}${path}`;
  }
  const sid = getClientSessionId();
  const sep = base.includes('?') ? '&' : '?';
  return `${base}${sep}session_id=${encodeURIComponent(sid)}`;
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
