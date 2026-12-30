import { useId, useState } from 'react';
import { api, getAuthToken, setAuthToken } from '../api.js';
import { ALL_SCENARIOS, CORE_SCENARIOS, SCENARIO_LABELS } from '../constants.js';

export default function ScenarioInjector({
  current,
  scenarios = CORE_SCENARIOS,
  onInjected,
  allowExtended = true,
  showParams = false,
}) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [needsToken, setNeedsToken] = useState(false);
  const [pendingScenario, setPendingScenario] = useState(null);
  const [tokenInput, setTokenInput] = useState(() => getAuthToken());
  const [showAll, setShowAll] = useState(() => allowExtended);
  const [severity, setSeverity] = useState(1.0);
  const [onsetOffsetH, setOnsetOffsetH] = useState(0);
  const [seed, setSeed] = useState('');
  const uid = useId();

  const visibleScenarios = showAll && allowExtended
    ? [...new Set([...scenarios, ...ALL_SCENARIOS])]
    : scenarios;

  const inject = async (s) => {
    setBusy(s);
    setError(null);
    setNeedsToken(false);
    try {
      const hasCustomParams = severity !== 1.0 || onsetOffsetH !== 0 || String(seed).trim() !== '';
      if (hasCustomParams) {
        await api.injectScenario(s, {
          severity,
          onset_offset_h: onsetOffsetH,
          seed: String(seed).trim() === '' ? null : Number(seed),
        });
      } else {
        await api.injectScenario(s);
      }
      setPendingScenario(null);
      onInjected?.(s);
    } catch (e) {
      setError(e.message);
      if (e?.status === 401 || /operator token needed/i.test(String(e?.message || ''))) {
        setNeedsToken(true);
        setPendingScenario(s);
      }
    } finally {
      setBusy(null);
    }
  };

  const applyTokenAndRetry = async (candidateToken) => {
    const clean = String(candidateToken || '').trim();
    if (!clean) return;
    setAuthToken(clean);
    setTokenInput(clean);
    const target = pendingScenario || current || 'bearing_wear';
    await inject(target);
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
            onClick={() => setShowAll((v) => !v)}
            data-testid="toggle-extended-scenarios"
          >
            {showAll ? 'Core 9' : 'All 18 Faults'}
          </button>
        )}
      </h2>
      {showParams && (
        <div className="injector-params" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: 8, marginBottom: 8 }}>
          <label className="field" htmlFor={`${uid}-sev`} style={{ fontSize: '0.74rem' }}>
            <span>Severity: <strong>{severity.toFixed(2)}</strong></span>
            <input
              id={`${uid}-sev`}
              aria-label="Fault severity"
              aria-valuetext={`${Math.round(severity * 100)} percent severity`}
              type="range"
              min="0.1"
              max="1"
              step="0.05"
              value={severity}
              onChange={(e) => setSeverity(Number(e.target.value))}
            />
          </label>
          <label className="field" htmlFor={`${uid}-onset`} style={{ fontSize: '0.74rem' }}>
            <span>Onset offset: <strong>{onsetOffsetH >= 0 ? `+${onsetOffsetH}` : onsetOffsetH}h</strong></span>
            <input
              id={`${uid}-onset`}
              aria-label="Onset offset hours"
              aria-valuetext={`${onsetOffsetH} hours`}
              type="range"
              min="-24"
              max="48"
              step="1"
              value={onsetOffsetH}
              onChange={(e) => setOnsetOffsetH(Number(e.target.value))}
            />
          </label>
          <label className="field" htmlFor={`${uid}-seed`} style={{ fontSize: '0.74rem' }}>
            <span>Seed</span>
            <input
              id={`${uid}-seed`}
              aria-label="Scenario seed"
              type="number"
              min="0"
              placeholder="auto"
              className="input-text"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
        </div>
      )}
      <div className="btn-row">
        {visibleScenarios.map((s) => (
          <button
            key={s}
            type="button"
            className={`btn ${current === s ? 'active' : ''}`}
            disabled={busy !== null}
            onClick={() => inject(s)}
          >
            {SCENARIO_LABELS[s] || s}
          </button>
        ))}
      </div>
      {error && (
        <div className="alert critical" role="alert" style={{ marginTop: 8, display: 'grid', gap: 6 }}>
          <div>{error}</div>
          {needsToken && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }} data-testid="injector-token-unlock">
              <input
                type="password"
                aria-label="Operator bearer token"
                className="input-text"
                style={{ flex: '1 1 160px', minInlineSize: 0 }}
                placeholder="Enter operator token (dev: twinforge-operator-dev)"
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') applyTokenAndRetry(tokenInput);
                }}
              />
              <button
                type="button"
                className="btn primary"
                disabled={busy !== null || !String(tokenInput).trim()}
                onClick={() => applyTokenAndRetry(tokenInput)}
                data-testid="injector-unlock-retry-btn"
              >
                Unlock &amp; Retry
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy !== null}
                onClick={() => applyTokenAndRetry('twinforge-operator-dev')}
                data-testid="injector-dev-token-btn"
              >
                Use Dev Token
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
