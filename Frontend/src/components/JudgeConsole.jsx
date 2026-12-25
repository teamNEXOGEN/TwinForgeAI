import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { api, getAuthToken, setAuthToken } from '../api.js';
import {
  ALL_SCENARIOS,
  EXTENDED_SCENARIOS,
  SCENARIO_LABELS,
  SENSOR_FAULT_SCENARIOS,
} from '../constants.js';

const BASELINE_ENV_SCENARIOS = [
  'normal_operation',
  'high_load_normal',
  'extreme_weather',
  'historical_failure_replay',
];

const PUMP_AND_MULTI_FAULTS = [
  'bearing_wear',
  'cavitation',
  'overheating',
  'seal_leakage',
  ...EXTENDED_SCENARIOS,
  'sudden_fault',
  'multi_fault',
];

const SHORTCUTS = [
  { key: 'J', desc: 'Toggle Judge Console drawer (token-protected)' },
  { key: 'T', desc: 'Start / toggle 3-minute Guided Tour' },
  { key: 'P', desc: 'Toggle Presentation Mode (large type, hide dev chrome)' },
  { key: '[ / ]', desc: 'Previous / Next Guided Tour step' },
  { key: '1 – 4', desc: 'Switch Dashboard, What-If, Evaluation, Replay (no reload)' },
  { key: '?', desc: 'Toggle keyboard shortcuts help' },
];

export default function JudgeConsole({
  open = false,
  onClose,
  currentScenario = 'normal_operation',
  playing = true,
  speed = 1,
  presentationMode = false,
  tourActive = false,
  onTogglePresentation,
  onStartTour,
}) {
  const dialogRef = useRef(null);
  const sheetRef = useRef(null);
  const pressedOutsideRef = useRef(false);
  const uid = useId();

  const [unlocked, setUnlocked] = useState(false);
  const [checking, setChecking] = useState(false);
  const [tokenInput, setTokenInput] = useState(() => getAuthToken());
  const [authError, setAuthError] = useState(null);

  const [severity, setSeverity] = useState(1.0);
  const [onsetOffsetH, setOnsetOffsetH] = useState(0);
  const [seed, setSeed] = useState('42');
  const [busyAction, setBusyAction] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [actionError, setActionError] = useState(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      if (typeof dlg.showModal === 'function') {
        if (!dlg.open) dlg.showModal();
      } else {
        dlg.setAttribute('open', '');
      }
    } else if (dlg.open) {
      if (typeof dlg.close === 'function') dlg.close();
      else dlg.removeAttribute('open');
    }
  }, [open]);

  const verifyToken = useCallback(async (candidate) => {
    const clean = typeof candidate === 'string' ? candidate.trim() : getAuthToken();
    if (!clean) {
      setUnlocked(false);
      return false;
    }
    setChecking(true);
    setAuthError(null);
    setAuthToken(clean);
    try {
      await api.getAdminStats();
      setUnlocked(true);
      return true;
    } catch (err) {
      setAuthToken('');
      setUnlocked(false);
      if (err?.status === 401 || err?.status === 403) {
        setAuthError(`Judge token rejected (${err.status}): enter the judge bearer token to unlock.`);
      } else {
        setAuthError(err?.message || 'Unable to verify judge token.');
      }
      return false;
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    if (!open || unlocked) return;
    const existing = getAuthToken();
    if (existing) {
      verifyToken(existing);
    }
  }, [open, unlocked, verifyToken]);

  const handleUnlockSubmit = async (e) => {
    e.preventDefault();
    if (!tokenInput.trim()) {
      setAuthError('Enter the judge bearer token.');
      return;
    }
    await verifyToken(tokenInput);
  };

  const handleLock = () => {
    setAuthToken('');
    setTokenInput('');
    setUnlocked(false);
    setFeedback(null);
    setActionError(null);
  };

  const runInject = async (scenario) => {
    setBusyAction(scenario);
    setActionError(null);
    setFeedback(null);
    try {
      const payload = {
        severity,
        onset_offset_h: onsetOffsetH,
      };
      if (String(seed).trim() !== '') {
        payload.seed = Number(seed);
      }
      const res = await api.injectScenario(scenario, payload);
      setFeedback(
        `Injected ${SCENARIO_LABELS[scenario] || scenario} (severity ${Number(res?.severity ?? severity).toFixed(2)}, onset ${res?.onset_offset_h ?? onsetOffsetH}h${payload.seed != null ? `, seed ${payload.seed}` : ''})`,
      );
    } catch (err) {
      if (err?.status === 401 || err?.status === 403) {
        setUnlocked(false);
        setAuthError(`Judge authorization required (${err.status}).`);
      }
      setActionError(err?.message || 'Failed to inject scenario.');
    } finally {
      setBusyAction(null);
    }
  };

  const runReplay = async (action, body) => {
    setBusyAction(`replay:${action}`);
    setActionError(null);
    setFeedback(null);
    try {
      await api.replay(action, body);
      setFeedback(action === 'reset' ? 'Twin reset to healthy baseline (tick 0).' : `Replay command: ${action}.`);
    } catch (err) {
      setActionError(err?.message || `Replay ${action} failed.`);
    } finally {
      setBusyAction(null);
    }
  };

  const isOutsideSheet = (e) => {
    const sheet = sheetRef.current;
    if (!sheet) return false;
    const r = sheet.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  return (
    <dialog
      ref={dialogRef}
      className="judge-dialog"
      aria-labelledby={`${uid}-title`}
      data-testid="judge-console-dialog"
      onCancel={(e) => {
        e.preventDefault();
        onClose?.();
      }}
      onPointerDown={(e) => {
        pressedOutsideRef.current = isOutsideSheet(e);
      }}
      onPointerUp={(e) => {
        if (pressedOutsideRef.current && isOutsideSheet(e)) {
          onClose?.();
        }
        pressedOutsideRef.current = false;
      }}
    >
      {open && (
        <aside ref={sheetRef} className="judge-drawer-sheet" data-testid="judge-console-drawer">
          <div className="judge-drawer-head">
            <div>
              <h1 id={`${uid}-title`} style={{ margin: 0, fontSize: '1.08rem' }}>
                Judge Console
              </h1>
              <div className="muted" style={{ fontSize: '0.78rem' }}>
                PS 4.5 Fault &amp; Sensor Matrix · Prompt 17 RBAC · Shortcut <kbd>J</kbd> / <kbd>Esc</kbd>
              </div>
            </div>
            <div className="btn-row">
              {unlocked && (
                <button type="button" className="btn" onClick={handleLock} data-testid="judge-lock-btn">
                  Lock
                </button>
              )}
              <button
                type="button"
                className="btn"
                onClick={onClose}
                autoFocus
                aria-label="Close Judge Console"
                data-testid="judge-close-btn"
              >
                Close ✕
              </button>
            </div>
          </div>

          {!unlocked ? (
            <form className="card" onSubmit={handleUnlockSubmit} data-testid="judge-auth-gate" style={{ marginTop: 8 }}>
              <h2>Judge Token Required (Prompt 17)</h2>
              <p className="muted" style={{ margin: '0 0 10px', fontSize: '0.84rem' }}>
                The Judge Console is hidden and locked by default. Enter a verified <strong>judge</strong> bearer token
                to unlock all {ALL_SCENARIOS.length} faults, severity/onset/seed controls, and live reset.
              </p>
              <label className="field" htmlFor={`${uid}-token`}>
                <span>Judge Bearer Token</span>
                <input
                  id={`${uid}-token`}
                  type="password"
                  className="input-text"
                  autoComplete="off"
                  placeholder="Enter TWINFORGE_JUDGE_TOKEN"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  data-testid="judge-token-input"
                />
              </label>
              <div className="btn-row" style={{ marginTop: 10 }}>
                <button type="submit" className="btn primary" disabled={checking} data-testid="judge-unlock-btn">
                  {checking ? 'Verifying…' : 'Unlock Judge Console'}
                </button>
              </div>
              {authError && (
                <div className="alert critical" role="alert" style={{ marginTop: 10 }} data-testid="judge-auth-error">
                  {authError}
                </div>
              )}
            </form>
          ) : (
            <div className="judge-drawer-body" data-testid="judge-console-unlocked">
              <section className="card">
                <h2>
                  <span>Presentation &amp; Guided Demo Controls</span>
                  <span className="badge ok">Judge Unlocked</span>
                </h2>
                <div className="btn-row">
                  <button
                    type="button"
                    className={`btn ${tourActive ? 'active' : 'primary'}`}
                    onClick={() => {
                      onStartTour?.();
                      onClose?.();
                    }}
                    data-testid="judge-start-tour-btn"
                  >
                    {tourActive ? 'Restart 3-Min Tour (T)' : 'Start 3-Min Guided Tour (T)'}
                  </button>
                  <button
                    type="button"
                    className={`btn ${presentationMode ? 'active' : ''}`}
                    aria-pressed={presentationMode}
                    onClick={() => onTogglePresentation?.()}
                    data-testid="judge-presentation-btn"
                  >
                    {presentationMode ? 'Presentation Mode: ON (P)' : 'Presentation Mode: OFF (P)'}
                  </button>
                </div>
              </section>

              <section className="card">
                <h2>
                  <span>Injection Tuning &amp; Reset</span>
                  <button
                    type="button"
                    className="btn danger"
                    disabled={busyAction !== null}
                    onClick={() => runReplay('reset')}
                    data-testid="judge-reset-btn"
                  >
                    Reset Twin
                  </button>
                </h2>
                <div className="judge-sliders-grid">
                  <label className="field" htmlFor={`${uid}-sev`}>
                    <span>Severity: <strong>{severity.toFixed(2)}</strong></span>
                    <input
                      id={`${uid}-sev`}
                      aria-label="Severity"
                      aria-valuetext={`${Math.round(severity * 100)} percent`}
                      type="range"
                      min="0.05"
                      max="1"
                      step="0.05"
                      value={severity}
                      onChange={(e) => setSeverity(Number(e.target.value))}
                      data-testid="judge-severity-slider"
                    />
                  </label>
                  <label className="field" htmlFor={`${uid}-onset`}>
                    <span>Onset offset: <strong>{onsetOffsetH >= 0 ? `+${onsetOffsetH}` : onsetOffsetH} h</strong></span>
                    <input
                      id={`${uid}-onset`}
                      aria-label="Onset offset"
                      aria-valuetext={`${onsetOffsetH} hours`}
                      type="range"
                      min="-24"
                      max="48"
                      step="1"
                      value={onsetOffsetH}
                      onChange={(e) => setOnsetOffsetH(Number(e.target.value))}
                      data-testid="judge-onset-slider"
                    />
                  </label>
                  <div className="field">
                    <label htmlFor={`${uid}-seed`}>Seed (deterministic RNG)</label>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <input
                        id={`${uid}-seed`}
                        aria-label="Seed"
                        type="number"
                        min="0"
                        className="input-text"
                        value={seed}
                        onChange={(e) => setSeed(e.target.value)}
                        data-testid="judge-seed-input"
                      />
                      <button type="button" className="btn" onClick={() => setSeed('42')}>
                        42
                      </button>
                    </div>
                  </div>
                </div>
                <div className="btn-row" style={{ marginTop: 8 }}>
                  <button type="button" className="btn" onClick={() => runReplay(playing ? 'pause' : 'play')}>
                    {playing ? 'Pause' : 'Play'}
                  </button>
                  {[1, 2, 5].map((sp) => (
                    <button
                      key={sp}
                      type="button"
                      className={`btn ${speed === sp ? 'active' : ''}`}
                      onClick={() => runReplay('speed', { speed: sp })}
                    >
                      {sp}×
                    </button>
                  ))}
                </div>
              </section>

              <section className="card">
                <h2>Baselines &amp; Extreme Weather ({BASELINE_ENV_SCENARIOS.length})</h2>
                <div className="btn-row">
                  {BASELINE_ENV_SCENARIOS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className={`btn ${currentScenario === s ? 'active' : ''}`}
                      disabled={busyAction !== null}
                      onClick={() => runInject(s)}
                      data-testid={`judge-inject-${s}`}
                    >
                      {SCENARIO_LABELS[s] || s}
                    </button>
                  ))}
                </div>
              </section>

              <section className="card">
                <h2>All 9 Pump Faults + Sudden &amp; Multi-Fault ({PUMP_AND_MULTI_FAULTS.length})</h2>
                <div className="btn-row">
                  {PUMP_AND_MULTI_FAULTS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className={`btn ${currentScenario === s ? 'active' : ''}`}
                      disabled={busyAction !== null}
                      onClick={() => runInject(s)}
                      data-testid={`judge-inject-${s}`}
                    >
                      {SCENARIO_LABELS[s] || s}
                    </button>
                  ))}
                </div>
              </section>

              <section className="card">
                <h2>Three Sensor Faults ({SENSOR_FAULT_SCENARIOS.length})</h2>
                <div className="btn-row">
                  {SENSOR_FAULT_SCENARIOS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className={`btn ${currentScenario === s ? 'active' : ''}`}
                      disabled={busyAction !== null}
                      onClick={() => runInject(s)}
                      data-testid={`judge-inject-${s}`}
                    >
                      {SCENARIO_LABELS[s] || s}
                    </button>
                  ))}
                </div>
              </section>

              {feedback && (
                <div className="banner-calm" role="status" data-testid="judge-feedback">
                  {feedback}
                </div>
              )}
              {actionError && (
                <div className="alert critical" role="alert" data-testid="judge-action-error">
                  {actionError}
                </div>
              )}

              <section className="card">
                <h2>Keyboard Shortcuts</h2>
                <ul className="shortcuts-list">
                  {SHORTCUTS.map((sc) => (
                    <li key={sc.key}>
                      <kbd>{sc.key}</kbd>
                      <span>{sc.desc}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          )}
        </aside>
      )}
    </dialog>
  );
}
