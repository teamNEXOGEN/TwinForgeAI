import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { usePolling } from './usePolling.js';

export function useRecommendation(scenario = null, episode = null) {
  const { data, error } = usePolling(api.getRecommendation, 2000);
  const [pending, setPending] = useState(false);
  const [localDecision, setLocalDecision] = useState(null);

  const actionKey = data?.action || null;
  const urgencyKey = data?.urgency || null;
  useEffect(() => {
    setLocalDecision(null);
  }, [scenario, episode, actionKey, urgencyKey]);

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
