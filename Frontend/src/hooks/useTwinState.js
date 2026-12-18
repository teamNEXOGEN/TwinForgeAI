import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { useWebSocket } from './useWebSocket.js';
import { STALE_MS } from '../constants.js';

const MAX_HISTORY = 180;

/** Live twin state: WebSocket push, REST fallback, rolling history, staleness detection. */
export function useTwinState() {
  const [state, setState] = useState(null);
  const [history, setHistory] = useState([]);
  const [lastUpdate, setLastUpdate] = useState(0);
  const [now, setNow] = useState(Date.now());
  const lastTick = useRef(-1);

  const ingest = useCallback((s) => {
    if (!s || s.tick === lastTick.current) return;
    lastTick.current = s.tick;
    setState(s);
    setLastUpdate(Date.now());
    setHistory((h) => [...h, s].slice(-MAX_HISTORY));
  }, []);

  const onMessage = useCallback((msg) => msg?.type === 'state' && ingest(msg.data), [ingest]);
  const wsStatus = useWebSocket(onMessage);

  // initial snapshot + REST fallback when socket is down
  useEffect(() => {
    api.getTelemetry(MAX_HISTORY).then((rows) => {
      if (rows?.length) {
        setHistory(rows);
        ingest(rows[rows.length - 1]);
      }
    }).catch(() => {});
  }, [ingest]);
  useEffect(() => {
    if (wsStatus === 'open') return undefined;
    const id = setInterval(() => api.getState().then(ingest).catch(() => {}), 2000);
    return () => clearInterval(id);
  }, [wsStatus, ingest]);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const stale = lastUpdate > 0 && now - lastUpdate > STALE_MS;
  return { state, history, wsStatus, stale, lastUpdate, ageMs: lastUpdate ? now - lastUpdate : null };
}
