import { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api.js';

export const TOUR_STEPS = [
  {
    id: 'normal_operation',
    title: '1. Normal Operation',
    ps45Item: 'PS 4.5 (1) Normal baseline & 9-component twin state',
    durationSec: 20,
    route: '/',
    targetSelector: '[data-testid="component-tiles"]',
    actionLabel: 'Reset to Normal',
    summary:
      'All 9 centrifugal pump nodes are healthy; load-conditioned Ridge baselines align with measured telemetry and RUL stays Null ("Healthy, not estimable").',
    runAction: async () => api.injectScenario('normal_operation'),
  },
  {
    id: 'heavy_load_normal',
    title: '2. Heavy Load Without Alarm',
    ps45Item: 'PS 4.5 (2) Challenge A1: Heavy load raises zero false alarms',
    durationSec: 20,
    route: '/',
    targetSelector: '[data-testid="status-pill"]',
    actionLabel: 'Inject High Load',
    summary:
      'Operating load climbs above 80%; expected values adapt upward with the duty curve so residual z-scores remain nominal and no alarm fires.',
    runAction: async () => api.injectScenario('high_load_normal'),
  },
  {
    id: 'bearing_wear',
    title: '3. Bearing Wear Injection',
    ps45Item: 'PS 4.5 (3) Challenge A2: Progressive fault injection & causal isolation',
    durationSec: 25,
    route: '/',
    targetSelector: '[data-testid="diagnosis-panel"]',
    actionLabel: 'Inject Bearing Wear',
    summary:
      'Bearing wear raises vibration and bearing temperature; causal propagation and calibrated classifier isolate Bearing degradation within persistence bounds.',
    runAction: async () => api.injectScenario('bearing_wear', { severity: 1.0, seed: 42 }),
  },
  {
    id: 'risk_rul_tightening',
    title: '4. Risk & RUL Tightening',
    ps45Item: 'PS 4.5 (4) CQR P10–P90 RUL interval tightening & calibrated risk',
    durationSec: 25,
    route: '/',
    targetSelector: '[data-testid="kpi-selected-rul"]',
    actionLabel: 'Accelerate Twin (2×)',
    summary:
      'As the degradation slope stabilizes, the CQR forecaster replaces "No trend yet" with a narrowing P10–P90 horizon while 24h failure probability rises.',
    runAction: async () => api.replay('speed', { speed: 2 }),
  },
  {
    id: 'three_whatifs',
    title: '5. Three What-Ifs',
    ps45Item: 'PS 4.5 (5) Challenge A3: Three counterfactuals, sensitivity & optimizer curve',
    durationSec: 30,
    route: '/whatif',
    targetSelector: '[data-testid="whatif-panel"]',
    actionLabel: 'Run & Pin 3 What-Ifs',
    summary:
      'Compare three twin-copy futures side-by-side: (+30% peak load, +25% load +12°C heat +25% damage, and scheduled optimal repair @ 24h) with sensitivity bands.',
    runAction: async () => {
      window.dispatchEvent(new CustomEvent('twinforge:run-three-whatifs'));
      return { ok: true };
    },
  },
  {
    id: 'approval',
    title: '6. Approval & Closed-Loop Reset',
    ps45Item: 'PS 4.5 (6) Human-in-the-loop approval, cost delta & timeline reset',
    durationSec: 20,
    route: '/',
    targetSelector: '[data-testid="recommendation-card"]',
    actionLabel: 'Approve Recommendation',
    summary:
      'Decision rail displays top-3 contributing factors, optimizer window, and cost-if-ignored; approving schedules a work order and resets repaired component health.',
    runAction: async () =>
      api.submitApproval('approve', 'PS 4.5 guided tour maintenance approval', {
        user: 'judge_tour',
        reason: 'PS 4.5 guided tour maintenance approval',
      }),
  },
  {
    id: 'sensor_drift',
    title: '7. Sensor Drift Injection',
    ps45Item: 'PS 4.5 (7) Sensor drift isolation without false critical trip',
    durationSec: 20,
    route: '/',
    targetSelector: '[data-testid="diagnosis-panel"]',
    actionLabel: 'Inject Sensor Drift',
    summary:
      'Isolated single-channel sensor drift triggers sensor_fault verdict, masks contaminated residuals to reduced quality, and avoids falsely tripping healthy asset nodes.',
    runAction: async () => api.injectScenario('sensor_drift', { severity: 1.0 }),
  },
  {
    id: 'evidence_page',
    title: '8. Evidence Page',
    ps45Item: 'PS 4.5 (8) Evidence page: offline vs live benchmarks & truth overlay',
    durationSec: 20,
    route: '/evaluation',
    targetSelector: '[data-testid="evidence-page"]',
    actionLabel: 'Highlight Evidence',
    summary:
      'Verify Challenge A1/A2/A3 metrics, RUL-vs-truth overlay, calibration reliability curve, S1–S7 stress badges, and one-click Evidence PDF export.',
    runAction: async () => ({ ok: true }),
  },
];

const TOTAL_SEC = TOUR_STEPS.reduce((acc, s) => acc + s.durationSec, 0);

function formatMMSS(sec) {
  const s = Math.max(0, Math.round(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, '0')}`;
}

export default function GuidedTour({
  active = false,
  stepIndex = 0,
  onStepChange,
  onClose,
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const [autoAdvance, setAutoAdvance] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState(null);
  const [actionErr, setActionErr] = useState(null);

  const safeIdx = Math.max(0, Math.min(TOUR_STEPS.length - 1, stepIndex));
  const step = TOUR_STEPS[safeIdx];

  // Clear elapsed clock when tour closes/reopens
  useEffect(() => {
    if (!active) {
      setElapsedSec(0);
      setActionMsg(null);
      setActionErr(null);
    }
  }, [active]);

  // 1-second 3-minute pacing clock while active
  useEffect(() => {
    if (!active) return undefined;
    const id = setInterval(() => {
      setElapsedSec((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(id);
  }, [active]);

  // Client-side SPA route transition (no page reload) + DOM spotlight highlight
  useEffect(() => {
    if (!active || !step) return undefined;
    if (location.pathname !== step.route) {
      navigate(step.route);
    }
    let highlightedEl = null;
    const timer = setTimeout(() => {
      if (!step.targetSelector) return;
      const el = document.querySelector(step.targetSelector);
      if (el) {
        el.classList.add('tour-spotlight');
        if (typeof el.scrollIntoView === 'function') {
          el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
        highlightedEl = el;
      }
    }, 60);

    return () => {
      clearTimeout(timer);
      if (highlightedEl) {
        highlightedEl.classList.remove('tour-spotlight');
      }
      document.querySelectorAll('.tour-spotlight').forEach((n) => n.classList.remove('tour-spotlight'));
    };
  }, [active, step, location.pathname, navigate]);

  // Optional auto-advance across the 3-minute step budget
  useEffect(() => {
    if (!active || !autoAdvance || !step) return undefined;
    const id = setTimeout(() => {
      if (safeIdx < TOUR_STEPS.length - 1) {
        onStepChange?.(safeIdx + 1);
      } else {
        setAutoAdvance(false);
      }
    }, step.durationSec * 1000);
    return () => clearTimeout(id);
  }, [active, autoAdvance, safeIdx, step, onStepChange]);

  const executeStepAction = useCallback(async () => {
    if (!step?.runAction) return;
    setActionBusy(true);
    setActionMsg(null);
    setActionErr(null);
    try {
      if (location.pathname !== step.route) {
        navigate(step.route);
      }
      await step.runAction();
      setActionMsg(`Executed: ${step.actionLabel}`);
    } catch (e) {
      setActionErr(e?.message || 'Step action failed (unlock Judge/Operator token if 401).');
    } finally {
      setActionBusy(false);
    }
  }, [step, location.pathname, navigate]);

  const go = (nextIdx) => {
    setActionMsg(null);
    setActionErr(null);
    onStepChange?.(Math.max(0, Math.min(TOUR_STEPS.length - 1, nextIdx)));
  };

  if (!active || !step) return null;

  return (
    <aside
      className="guided-tour-dock"
      role="region"
      aria-label="Guided 3-minute PS 4.5 tour"
      data-testid="guided-tour"
    >
      <div className="guided-tour-head">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span className="badge ok mono">
            Step {safeIdx + 1}/{TOUR_STEPS.length} · ~{step.durationSec}s
          </span>
          <span className="badge info" data-testid="tour-ps45-item">
            {step.ps45Item}
          </span>
          <span className="muted mono" style={{ fontSize: '0.76rem' }} data-testid="tour-clock">
            {formatMMSS(elapsedSec)} / {formatMMSS(TOTAL_SEC)}
          </span>
        </div>
        <div className="btn-row">
          <button
            type="button"
            className={`btn ${autoAdvance ? 'active' : ''}`}
            onClick={() => setAutoAdvance((v) => !v)}
            aria-pressed={autoAdvance}
            data-testid="tour-auto-btn"
          >
            {autoAdvance ? 'Auto: ON' : 'Auto: OFF'}
          </button>
          <button type="button" className="btn" onClick={onClose} data-testid="tour-close-btn">
            End Tour
          </button>
        </div>
      </div>

      <div className="guided-tour-progress" aria-hidden="true">
        <span style={{ width: `${Math.round(((safeIdx + 1) / TOUR_STEPS.length) * 100)}%` }} />
      </div>

      <div className="guided-tour-body">
        <div>
          <div style={{ fontWeight: 700, fontSize: '0.96rem' }} data-testid="tour-step-title">
            {step.title}
          </div>
          <p className="muted" style={{ margin: '3px 0 0', fontSize: '0.82rem' }}>
            {step.summary}
          </p>
        </div>
        <div className="btn-row" style={{ alignItems: 'center' }}>
          <button
            type="button"
            className="btn"
            disabled={safeIdx === 0}
            onClick={() => go(safeIdx - 1)}
            data-testid="tour-prev-btn"
          >
            ← Prev ([)
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={actionBusy}
            onClick={executeStepAction}
            data-testid="tour-action-btn"
          >
            {actionBusy ? 'Running…' : step.actionLabel}
          </button>
          {safeIdx < TOUR_STEPS.length - 1 ? (
            <button
              type="button"
              className="btn"
              onClick={() => go(safeIdx + 1)}
              data-testid="tour-next-btn"
            >
              Next (]) →
            </button>
          ) : (
            <button type="button" className="btn ok" onClick={onClose} data-testid="tour-finish-btn">
              Finish Demo ✓
            </button>
          )}
        </div>
      </div>

      <div className="guided-tour-pills" role="tablist" aria-label="Tour steps">
        {TOUR_STEPS.map((st, idx) => (
          <button
            key={st.id}
            type="button"
            role="tab"
            aria-selected={idx === safeIdx}
            className={`chip ${idx === safeIdx ? 'on' : ''}`}
            onClick={() => go(idx)}
            data-testid={`tour-pill-${st.id}`}
          >
            {idx + 1}. {st.title.replace(/^\d+\.\s*/, '')}
          </button>
        ))}
      </div>

      {actionMsg && (
        <div className="muted mono" style={{ fontSize: '0.76rem' }} role="status" data-testid="tour-action-status">
          {actionMsg}
        </div>
      )}
      {actionErr && (
        <div className="alert critical" role="alert" style={{ fontSize: '0.78rem' }} data-testid="tour-action-error">
          {actionErr}
        </div>
      )}
    </aside>
  );
}
