import { useCallback, useState } from 'react';
import { api } from '../api.js';
import { usePolling } from './usePolling.js';

export function useRecommendation() {
  const { data, error } = usePolling(api.getRecommendation, 2000);
  const [pending, setPending] = useState(false);
  const [localDecision, setLocalDecision] = useState(null);
  const decide = useCallback(async (decision, note) => {
    setPending(true);
    try {
      const r = await api.submitApproval(decision, note);
      setLocalDecision(r);
    } finally {
      setPending(false);
    }
  }, []);
  return { recommendation: data, error, decide, pending, decision: localDecision || data?.approval || null };
}
