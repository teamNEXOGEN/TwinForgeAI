import { useState } from 'react';
import { api } from '../api.js';
import { SCENARIO_LABELS } from '../constants.js';

export default function ScenarioInjector({ current, scenarios = Object.keys(SCENARIO_LABELS), onInjected }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const inject = async (s) => {
    setBusy(s);
    setError(null);
    try {
      await api.injectScenario(s);
      onInjected?.(s);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="card">
      <h2>Inject scenario</h2>
      <div className="btn-row">
        {scenarios.map((s) => (
          <button key={s} className={`btn ${current === s ? 'active' : ''}`} disabled={busy !== null} onClick={() => inject(s)}>
            {SCENARIO_LABELS[s] || s}
          </button>
        ))}
      </div>
      {error && <div className="alert critical" role="alert" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  );
}
