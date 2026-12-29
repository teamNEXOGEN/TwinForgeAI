import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { useWebSocket } from './useWebSocket.js';
import { STALE_MS } from '../constants.js';
import { stateV1FromV2 } from '../utils/v2Adapter.js';

const MAX_HISTORY = 180;

/** Live twin state: WebSocket v2 push (with v1 compatibility), REST fallback, /api/health metadata, staleness detection. */
export function useTwinState() {
  const [state, setState] = useState(null);
  const [stateV2, setStateV2] = useState(null);
  const [healthMeta, setHealthMeta] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyV2, setHistoryV2] = useState([]);
  const [lastUpdate, setLastUpdate] = useState(0);
  const [now, setNow] = useState(Date.now());
  const lastTick = useRef(-1);
  const lastControlSig = useRef('');
  const lastModeSig = useRef('');
  const healthRef = useRef(null);

  const refreshHealth = useCallback(() => {
    if (typeof api.health !== 'function') return;
    api.health()
      .then((h) => {
        if (h) {
          healthRef.current = h;
          setHealthMeta(h);
        }
      })
      .catch(() => {});
  }, []);

  const ingestV2 = useCallback((v2) => {
    if (!v2) return;
    setStateV2(v2);
    const hMeta = healthRef.current;
    const v1 = stateV1FromV2(v2, hMeta);
    const modeSig = `${v1.engine_mode ?? ''}|${v1.is_fallback ?? ''}|${v1.forecaster_loaded ?? ''}`;
    if (modeSig !== lastModeSig.current) {
      lastModeSig.current = modeSig;
      refreshHealth();
    }
    const sig = `${modeSig}|${v2.speed ?? ''}|${v2.playing ?? ''}|${v2.scenario ?? ''}|${v2.episode ?? ''}|${v2.status ?? ''}`;
    if (v2.tick === lastTick.current) {
      if (sig !== lastControlSig.current) {
        lastControlSig.current = sig;
        setState(v1);
      }
      return;
    }
    lastTick.current = v2.tick;
    lastControlSig.current = sig;
    setState(v1);
    setLastUpdate(Date.now());
    setHistory((h) => [...h, v1].slice(-MAX_HISTORY));
    setHistoryV2((h) => [...h, v2].slice(-MAX_HISTORY));
  }, [refreshHealth]);

  const ingest = useCallback((s) => {
    if (!s) return;
    const modeSig = `${s.engine_mode ?? ''}|${s.is_fallback ?? ''}|${s.forecaster_loaded ?? ''}`;
    if (modeSig !== lastModeSig.current) {
      lastModeSig.current = modeSig;
      refreshHealth();
    }
    const sig = `${modeSig}|${s.speed ?? ''}|${s.playing ?? ''}|${s.scenario ?? ''}|${s.episode ?? ''}|${s.status ?? ''}`;
    if (s.tick === lastTick.current) {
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

  const onMessage = useCallback((msg) => {
    if (msg?.type === 'state_v2') ingestV2(msg.data);
    else if (msg?.type === 'state') ingest(msg.data);
  }, [ingestV2, ingest]);
  const wsStatus = useWebSocket(onMessage, '2');

  useEffect(() => {
    refreshHealth();
    const id = setInterval(refreshHealth, 15000);
    return () => clearInterval(id);
  }, [refreshHealth]);

  // Initial v2 + history hydration (cleanly falls back to v1 REST if v2 is unavailable in legacy mocks)
  useEffect(() => {
    let alive = true;
    if (typeof api.getStateV2 === 'function') {
      api.getStateV2().then((v2) => {
        if (alive && v2?.components) ingestV2(v2);
      }).catch(() => {});
    }
    api.getTelemetry(MAX_HISTORY).then((rows) => {
      if (alive && rows?.length) {
        setHistory(rows);
        if (lastTick.current < 0) ingest(rows[rows.length - 1]);
      }
    }).catch(() => {});
    return () => {
      alive = false;
    };
  }, [ingest, ingestV2]);

  useEffect(() => {
    if (wsStatus === 'open') return undefined;
    const poll = () => {
      if (typeof api.getStateV2 === 'function') {
        api.getStateV2()
          .then((v2) => (v2?.components ? ingestV2(v2) : api.getState().then(ingest)))
          .catch(() => api.getState().then(ingest).catch(() => {}));
      } else {
        api.getState().then(ingest).catch(() => {});
      }
    };
    const id = setInterval(poll, 2000);
    return () => clearInterval(id);
  }, [wsStatus, ingest, ingestV2]);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const stale = lastUpdate > 0 && now - lastUpdate > STALE_MS;
  return { state, stateV2, healthMeta, history, historyV2, wsStatus, stale, lastUpdate, ageMs: lastUpdate ? now - lastUpdate : null };
}
