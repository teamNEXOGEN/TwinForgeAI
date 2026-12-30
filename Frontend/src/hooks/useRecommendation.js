import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { usePolling } from './usePolling.js';

export function useRecommendation(scenario = null, episode = null) {
  const { data, error } = usePolling(api.getRecommendation, 2000);
  const [pending, setPending] = useState(false);
  const [decideError, setDecideError] = useState(null);
  const [localDecision, setLocalDecision] = useState(null);

  const actionKey = data?.action || null;
  const urgencyKey = data?.urgency || null;
  useEffect(() => {
    setLocalDecision(null);
    setDecideError(null);
  }, [scenario, episode, actionKey, urgencyKey]);

  const decide = useCallback(async (decision, note, extra = {}) => {
    setPending(true);
    setDecideError(null);
    try {
      const r = await api.submitApproval(decision, note, extra);
      setLocalDecision(r);
      return r;
    } catch (e) {
      setDecideError(e);
      return null;
    } finally {
      setPending(false);
    }
  }, []);

  return {
    recommendation: data,
    error,
    decideError,
    decide,
    pending,
    decision: localDecision || data?.approval || null,
  };
}
