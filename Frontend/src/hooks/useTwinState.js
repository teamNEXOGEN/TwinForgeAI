import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { useWebSocket } from './useWebSocket.js';
import { STALE_MS } from '../constants.js';

const MAX_HISTORY = 180;

/** Live twin state: WebSocket push, REST fallback, /api/health metadata, rolling history, staleness detection. */
export function useTwinState() {
  const [state, setState] = useState(null);
  const [healthMeta, setHealthMeta] = useState(null);
  const [history, setHistory] = useState([]);
  const [lastUpdate, setLastUpdate] = useState(0);
  const [now, setNow] = useState(Date.now());
  const lastTick = useRef(-1);
  const lastControlSig = useRef('');
  const lastModeSig = useRef('');

  const refreshHealth = useCallback(() => {
    if (typeof api.health !== 'function') return;
    api.health()
      .then((h) => {
        if (h) setHealthMeta(h);
      })
      .catch(() => {});
  }, []);

  const ingest = useCallback((s) => {
    if (!s) return;
    const modeSig = `${s.engine_mode ?? ''}|${s.is_fallback ?? ''}|${s.forecaster_loaded ?? ''}`;
    if (modeSig !== lastModeSig.current) {
      lastModeSig.current = modeSig;
      refreshHealth();
    }
    const sig = `${modeSig}|${s.speed ?? ''}|${s.playing ?? ''}`;
    if (s.tick === lastTick.current) {
      // Allow same-tick engine-mode/fallback/speed/pause updates to reach UI immediately without resetting staleness timer.
      if (sig !== lastControlSig.current) {
        lastControlSig.current = sig;
        setState(s);
      }
      return;
    }
    lastTick.current = s.tick;
    lastControlSig.current = sig;
    setState(s);
    setLastUpdate(Date.now());
    setHistory((h) => [...h, s].slice(-MAX_HISTORY));
  }, [refreshHealth]);

  const onMessage = useCallback((msg) => msg?.type === 'state' && ingest(msg.data), [ingest]);
  const wsStatus = useWebSocket(onMessage);

  useEffect(() => {
    refreshHealth();
    const id = setInterval(refreshHealth, 15000);
    return () => clearInterval(id);
  }, [refreshHealth]);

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
  return { state, healthMeta, history, wsStatus, stale, lastUpdate, ageMs: lastUpdate ? now - lastUpdate : null };
}
