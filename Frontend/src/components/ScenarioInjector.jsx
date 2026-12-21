import { useState } from 'react';
import { api } from '../api.js';
import { CORE_SCENARIOS, EXTENDED_SCENARIOS, SCENARIO_LABELS } from '../constants.js';

export default function ScenarioInjector({ current, scenarios = CORE_SCENARIOS, onInjected, allowExtended = true }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [showExtended, setShowExtended] = useState(() => EXTENDED_SCENARIOS.includes(current));

  const visibleScenarios = showExtended && allowExtended
    ? [...new Set([...scenarios, ...EXTENDED_SCENARIOS])]
    : scenarios;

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
      <h2>
        <span>Inject scenario</span>
        {allowExtended && (
          <button
            type="button"
            className="btn"
            style={{ minBlockSize: 26, padding: '2px 8px', fontSize: '0.72rem' }}
            onClick={() => setShowExtended((v) => !v)}
            data-testid="toggle-extended-scenarios"
          >
            {showExtended ? 'Core 9' : '+5 Extended Faults'}
          </button>
        )}
      </h2>
      <div className="btn-row">
        {visibleScenarios.map((s) => (
          <button key={s} className={`btn ${current === s ? 'active' : ''}`} disabled={busy !== null} onClick={() => inject(s)}>
            {SCENARIO_LABELS[s] || s}
          </button>
        ))}
      </div>
      {error && <div className="alert critical" role="alert" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  );
}
