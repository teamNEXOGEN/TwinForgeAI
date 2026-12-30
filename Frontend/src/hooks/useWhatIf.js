import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';

export function useWhatIf() {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [responseMs, setResponseMs] = useState(null);
  const abortRef = useRef(null);

  const run = useCallback(async (params) => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    const t0 = performance.now();
    try {
      const data = await api.runWhatIf(params, { signal: controller.signal });
      if (!controller.signal.aborted) {
        setResult(data);
        setResponseMs(Math.round(performance.now() - t0));
      }
    } catch (e) {
      if (e?.name !== 'AbortError') {
        setError(e);
      }
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => () => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
  }, []);

  return { result, loading, error, responseMs, run };
}
