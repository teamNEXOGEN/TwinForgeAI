import { useCallback, useState } from 'react';
import { api } from '../api.js';

export function useWhatIf() {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [responseMs, setResponseMs] = useState(null);
  const run = useCallback(async (params) => {
    setLoading(true);
    setError(null);
    const t0 = performance.now();
    try {
      setResult(await api.runWhatIf(params));
      setResponseMs(Math.round(performance.now() - t0));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);
  return { result, loading, error, responseMs, run };
}
