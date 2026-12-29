import { Suspense, lazy, useEffect, useMemo, useRef, useState } from 'react';
import { useTwin } from '../TwinContext.jsx';
import { useRecommendation } from '../hooks/useRecommendation.js';
import { api } from '../api.js';
import LoadingSpinner from '../components/LoadingSpinner.jsx';
import ComponentTiles from '../components/ComponentTiles.jsx';
import ConfidenceBand from '../components/ConfidenceBand.jsx';
import ApprovalButtons from '../components/ApprovalButtons.jsx';
import TelemetryChart from '../components/TelemetryChart.jsx';
import RiskRulChart from '../components/RiskRulChart.jsx';
import AnomalyAlerts from '../components/AnomalyAlerts.jsx';
import DiagnosisPanel from '../components/DiagnosisPanel.jsx';
import ComponentGraphView from '../components/ComponentGraphView.jsx';
import WorkOrderDrawer from '../components/WorkOrderDrawer.jsx';
import DiagnosticsDrawer from '../components/DiagnosticsDrawer.jsx';
import ExportReportButton from '../components/ExportReportButton.jsx';
import { STATUS_LABELS } from '../constants.js';
import { formatHours, formatNumber, formatPercent, formatTime } from '../utils/format.js';
import {
  COMPONENT_META_V2,
  PUMP_GRAPH_V2,
  SCHEMATIC_TO_V2_DEFAULT,
  normalizeComponentsV2,
  normalizeSignalsV2,
} from '../utils/v2Adapter.js';
import '../styles/trip.css';

const PumpSchematic = lazy(() => import('../components/PumpSchematic.jsx'));

const RANK = { normal: 0, healthy: 0, warning: 1, critical: 2 };

function mapComponentsToSchematic(v2Components = []) {
  const buckets = {};
  for (const c of v2Components) {
    const schId = COMPONENT_META_V2[c.id]?.schematicId || c.id;
    const health = c.healthFrac ?? (typeof c.health === 'number' ? (c.health > 1.0001 ? c.health / 100 : c.health) : 1);
    const status = c.status || 'normal';
    const prev = buckets[schId];
    if (!prev) {
      buckets[schId] = { id: schId, health, status };
    } else {
      buckets[schId] = {
        id: schId,
        health: Math.min(prev.health, health),
        status: (RANK[status] || 0) >= (RANK[prev.status] || 0) ? status : prev.status,
      };
    }
  }
  return Object.values(buckets);
}

function formatDeadlineVal(h) {
  const n = Number(h);
  if (!Number.isFinite(n)) return '0';
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

export function Dashboard({ presentationMode = false } = {}) {
  const {
    state,
    stateV2,
    healthMeta,
    history,
    historyV2,
    stale,
    ageMs,
    selectedComponent,
    setSelectedComponent,
  } = useTwin();
  const { recommendation, decide, pending, decision, decideError } = useRecommendation(state?.scenario, state?.episode);
  const [modes, setModes] = useState({});
  const [woDrawerOpen, setWoDrawerOpen] = useState(false);
  const [diagDrawerOpen, setDiagDrawerOpen] = useState(false);
  const [woRefresh, setWoRefresh] = useState(0);
  const [wo, setWo] = useState(null);
  const [woBusy, setWoBusy] = useState(false);
  const [woErr, setWoErr] = useState(null);
  const lastRootCauseRef = useRef(null);

  useEffect(() => {
    api.getFailureModes(true).then(setModes).catch(() => {});
  }, []);

  const componentsV2 = useMemo(() => {
    const list = normalizeComponentsV2(stateV2, historyV2);
    if (list.length) return list;
    return state?.components || [];
  }, [stateV2, historyV2, state?.components]);

  const signalsV2 = useMemo(() => normalizeSignalsV2(stateV2), [stateV2]);
  const schematicComponents = useMemo(() => mapComponentsToSchematic(componentsV2), [componentsV2]);

  const rootCauseV2 = stateV2?.diagnosis?.verdict === 'asset'
    ? (stateV2?.diagnosis?.top3?.[0]?.component || stateV2?.diagnosis?.causal_path?.[0] || null)
    : (state?.diagnosis?.component || null);

  // Automatically highlight the primary affected component when a new fault is diagnosed.
  useEffect(() => {
    if (rootCauseV2 && rootCauseV2 !== lastRootCauseRef.current) {
      setSelectedComponent(rootCauseV2);
    }
    lastRootCauseRef.current = rootCauseV2;
  }, [rootCauseV2, setSelectedComponent]);

  if (!state) return <LoadingSpinner label="Connecting to twin…" />;

  const t = state.telemetry || {};
  const highLoadNormal = t.load_pct >= 80 && state.status === 'normal';
  const isFallback = Boolean(state.is_fallback || state.engine_mode === 'fallback' || state.engine_mode === 'simulated');
  const effectiveForecasterLoaded = healthMeta?.forecaster_loaded ?? state.forecaster_loaded ?? null;
  const riskIsCalibrated = !isFallback && Boolean(effectiveForecasterLoaded) && state.risk_24h !== null && state.risk_24h !== undefined;
  const displayedRisk = riskIsCalibrated ? state.risk_24h : state.risk;

  const primaryCompId = rootCauseV2 || selectedComponent;
  const primaryObj = componentsV2.find((c) => c.id === primaryCompId) || componentsV2[0] || null;
  const selectedObj = componentsV2.find((c) => c.id === selectedComponent) || primaryObj;

  const schematicSelectedId = COMPONENT_META_V2[selectedComponent]?.schematicId || 'motor';
  const schematicRootCause = rootCauseV2 ? (COMPONENT_META_V2[rootCauseV2]?.schematicId || rootCauseV2) : null;

  const handleSelectSchematic = (schId) => {
    if (!schId) return;
    const mapped = SCHEMATIC_TO_V2_DEFAULT[schId] || schId;
    setSelectedComponent(mapped);
  };

  // Q1: What is wrong
  const v2Diag = stateV2?.diagnosis;
  const top1 = Array.isArray(v2Diag?.top3) ? v2Diag.top3[0] : null;
  const isSensorFault = state.diagnosis ? Boolean(state.diagnosis.sensor_fault) : v2Diag?.verdict === 'sensor';
  const hasFault = Boolean(state.diagnosis || (v2Diag && v2Diag.verdict && v2Diag.verdict !== 'healthy' && v2Diag.verdict !== 'normal'));
  const diagnosisLabel = hasFault
    ? (state.diagnosis?.label || (isSensorFault ? 'Sensor fault detected' : (top1?.mode ? top1.mode.replace(/_/g, ' ') : 'Asset degradation')))
    : 'No fault identified';
  const primaryLabel = COMPONENT_META_V2[primaryCompId]?.label || primaryCompId || 'pump';
  const diagConfidence = state.diagnosis?.confidence ?? top1?.probability ?? recommendation?.confidence ?? null;

  // Q2: How soon (RUL + interval)
  const activeRul = (primaryObj?.rul || state.rul_hours) ?? {};
  const rulReason = activeRul.reason || state.rul_reason || (activeRul.p50 == null ? 'no_trend' : null);
  const rulDisplayMode = activeRul.display_mode ?? state.rul_display_mode ?? null;
  const rulReliable = activeRul.reliable ?? state.rul_reliable ?? null;
  const rulSummaryText = activeRul.p50 != null
    ? `${formatHours(activeRul.p50)} (${formatHours(activeRul.p10)}–${formatHours(activeRul.p90)})`
    : (rulDisplayMode === 'withheld' || rulReliable === false || rulReason === 'not_reliable'
      ? 'RUL withheld (unreliable)'
      : (rulDisplayMode === 'lower_bound' && activeRul.p10 != null
        ? `RUL >= ${formatHours(activeRul.p10)}`
        : (rulReason === 'tripped'
          ? '0 h · Pump tripped'
          : (rulReason === 'healthy' ? 'Healthy, not estimable' : 'No degradation trend'))));

  // Q3: What to do
  const rec = recommendation;
  const actByH = rec && Object.prototype.hasOwnProperty.call(rec, 'act_by_hours')
    ? rec.act_by_hours
    : (rec?.optimal_repair_at_h ?? null);
  const activeWo = wo || rec?.work_order || null;

  // Q4: How sure
  const qMap = { ...(state?.quality || {}), ...(state?.quality_extra || {}) };
  const badSensors = Object.entries(qMap).filter(([, q]) => q && q !== 'ok');

  // Single unified status banner
  let bannerTone = 'normal';
  let bannerText = `System nominal — all ${componentsV2.length} pump components within load-conditioned baseline (${formatNumber(t.load_pct, 0)}% load, ${formatNumber(t.ambient_temp_c, 0)} °C).`;
  if (state.pump_state === 'tripped' && state.trip) {
    bannerTone = 'critical';
    bannerText = `${state.trip.kind === 'shutdown' ? 'PUMP SHUT DOWN' : 'PUMP TRIPPED AND STOPPED'}: ${state.trip.reason}. Lock out, inspect, or Reset.`;
  } else if (stale) {
    bannerTone = 'warning';
    const ageText = ageMs !== null && ageMs !== undefined ? ` (${Math.round(ageMs / 1000)} s old)` : '';
    bannerText = `Data is stale${ageText} — showing last known twin state.`;
  } else if (isSensorFault) {
    bannerTone = 'warning';
    bannerText = `Sensor fault detected (${badSensors.map(([k, q]) => `${k}: ${q}`).join(', ') || 'quality degraded'}) — verify instrumentation; asset is not at fault.`;
  } else if (state.status === 'critical' || state.status === 'warning') {
    bannerTone = state.status;
    bannerText = `${STATUS_LABELS[state.status] || state.status}: ${diagnosisLabel} affecting ${primaryLabel} (Health ${formatPercent(state.health_score)}).`;
  } else if (highLoadNormal) {
    bannerTone = 'normal';
    bannerText = `High load nominal (${formatNumber(t.load_pct, 0)}% load) — elevated temperatures & current match healthy baseline (0 false alarms).`;
  } else if (isFallback || effectiveForecasterLoaded === false) {
    bannerTone = 'warning';
    bannerText = isFallback
      ? 'AI/ML engine running in degraded fallback mode — inspect Diagnostics for active model status.'
      : 'CQR forecaster unavailable — risk and RUL running in heuristic fallback mode.';
  }

  const createWo = async () => {
    setWoBusy(true);
    setWoErr(null);
    try {
      const created = await api.createWorkOrderFromRecommendation();
      setWo(created);
      setWoRefresh((n) => n + 1);
      setWoDrawerOpen(true);
    } catch (e) {
      setWoErr(e.message);
    } finally {
      setWoBusy(false);
    }
  };

  return (
    <main className="page page-v2-cockpit dashboard-triage" data-testid="dashboard-page">
      {/* 1. Single Status Banner + Compact Toolbar */}
      <div className={`status-banner ${bannerTone}`} role={bannerTone === 'normal' ? 'status' : 'alert'} data-testid="dashboard-status-banner">
        <div className="status-banner-main">
          <span className={`pill ${bannerTone}`}>
            <span className="dot" aria-hidden="true" />
            {state.pump_state === 'tripped' ? 'Tripped' : (STATUS_LABELS[state.status] || state.status)}
          </span>
          <span className="status-banner-text">{bannerText}</span>
        </div>
        <div className="status-banner-actions">
          <button
            type="button"
            className="btn"
            onClick={() => setDiagDrawerOpen(true)}
            data-testid="toggle-diagnostics-drawer"
          >
            Diagnostics
          </button>
          <button
            type="button"
            className="btn dev-only"
            onClick={() => setWoDrawerOpen((v) => !v)}
            data-testid="toggle-wo-drawer"
          >
            {woDrawerOpen ? 'Hide Work Orders' : 'Work Orders'}
          </button>
          <ExportReportButton state={state} recommendation={recommendation} />
        </div>
      </div>

      {/* 2. Four Ordered Triage Questions: What is wrong -> How soon -> What to do -> How sure */}
      <section className="triage-strip" aria-label="Primary operational triage" data-testid="four-questions-strip">
        {/* Q1: What is wrong */}
        <article className={`card triage-card ${hasFault ? (isSensorFault ? 'tone-warn' : 'tone-crit') : 'tone-ok'}`} data-testid="q1-what-is-wrong">
          <div className="triage-step">1. What is wrong</div>
          <div className="triage-value" data-testid="q1-diagnosis-label">{diagnosisLabel}</div>
          <div className="triage-meta">
            <span>Primary component: <strong>{isSensorFault ? 'Instrumentation' : primaryLabel}</strong></span>
            {rootCauseV2 && (
              <span className="badge warning" data-testid="q1-primary-badge">Root cause: {primaryLabel}</span>
            )}
          </div>
        </article>

        {/* Q2: How soon */}
        <article className="card triage-card" data-testid="q2-how-soon">
          <div className="triage-step">2. How soon ({primaryLabel})</div>
          <div className="triage-value mono" data-testid="kpi-selected-rul">{rulSummaryText}</div>
          <div style={{ marginTop: 4 }}>
            <ConfidenceBand
              {...activeRul}
              p25={state.rul_p25_h}
              reason={rulReason}
              display_mode={rulDisplayMode}
              reliable={rulReliable}
              out_of_envelope_score={activeRul.out_of_envelope_score ?? state.out_of_envelope_score}
              widening_factor={activeRul.widening_factor ?? state.rul_widening_factor}
              rate_per_h={activeRul.rate_per_h ?? state.rul_rate_per_h}
            />
          </div>
        </article>

        {/* Q3: What to do + Approve / Modify / Reject */}
        <article className="card triage-card" data-testid="q3-what-to-do">
          <div className="triage-step" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
            <span>3. What to do</span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <span className="badge ok" data-testid="rec-selected-comp">
                Focus: {COMPONENT_META_V2[selectedComponent]?.label || selectedComponent}
              </span>
              <span className={`badge ${decision ? (decision.decision === 'reject' ? 'critical' : 'ok') : 'warning'}`} data-testid="approval-state-badge">
                {decision ? `${decision.decision.toUpperCase()}${decision.ts ? ` · ${formatTime(decision.ts)}` : ''}` : 'Pending Review'}
              </span>
            </span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 6 }}>
            <div className="triage-value" data-testid="rec-action">{rec?.action || 'Waiting…'}</div>
            {actByH !== null && rec?.urgency !== 'normal' && (
              <span className="badge warning mono" data-testid="act-by-countdown">
                {actByH <= 0 ? 'Act now (0h)' : `Within ${formatDeadlineVal(actByH)} h`}
              </span>
            )}
          </div>
          <div style={{ marginTop: 6 }}>
            <ApprovalButtons onDecide={decide} disabled={pending} decision={decision} error={decideError} />
          </div>
        </article>

        {/* Q4: How sure */}
        <article className="card triage-card" data-testid="q4-how-sure">
          <div className="triage-step">4. How sure</div>
          <div className="triage-value mono" data-testid="kpi-risk">
            Risk {formatPercent(displayedRisk)}
            <span className="muted" style={{ fontSize: '0.78rem', fontWeight: 500, marginLeft: 6 }}>
              · Conf {diagConfidence != null ? formatPercent(diagConfidence) : '–'}
            </span>
          </div>
          <div className="triage-meta mono">
            <span data-testid="kpi-health">Health {formatPercent(state.health_score)}</span>
            <span data-testid="kpi-anomaly">z {formatNumber(state.anomaly_score, 2)}</span>
            {riskIsCalibrated ? (
              <span className="badge ok" data-testid="calibrated-risk-badge">Calibrated · 24h</span>
            ) : (
              <span className="badge warning" data-testid="uncalibrated-risk-badge">Uncalibrated</span>
            )}
            <span className={`badge ${badSensors.length === 0 ? 'ok' : 'warning'}`}>
              {badSensors.length === 0 ? 'Sensors ok' : `${badSensors.length} ${badSensors[0][1]}`}
            </span>
          </div>
        </article>
      </section>

      {/* 3. First-Screen Main Stage (Fits 1366x768): Lazy 3D Pump View + Component/Action Context */}
      <section className="dashboard-first-stage" data-testid="dashboard-first-stage">
        <div className="cockpit-hero-3d" data-testid="cockpit-hero-3d">
          <Suspense
            fallback={
              <div className="card tf-compact-card" style={{ minHeight: 330, display: 'grid', placeItems: 'center' }} data-testid="schematic-loading">
                <div className="muted">Loading lazy 3D pump schematic…</div>
              </div>
            }
          >
            <PumpSchematic
              components={schematicComponents}
              telemetry={t}
              history={history}
              status={state.status}
              rootCause={schematicRootCause}
              selectedId={schematicSelectedId}
              rulHours={selectedObj?.rul || state.rul_hours}
              rulReason={selectedObj?.rul?.reason || state.rul_reason}
              tripped={state.pump_state === 'tripped'}
              tripKind={state.trip?.kind}
              onSelect={handleSelectSchematic}
            />
          </Suspense>
        </div>

        <div className="dashboard-side-col">
          <ComponentTiles
            components={componentsV2}
            selectedId={selectedComponent}
            onSelect={setSelectedComponent}
          />

          <div className="card tf-compact-card" data-testid="triage-rationale-card">
            <h2>
              <span>Rationale &amp; Work Order</span>
              <span className="muted mono" style={{ fontSize: '0.72rem' }}>
                Load {formatNumber(t.load_pct, 0)}% · {formatNumber(t.ambient_temp_c, 0)} °C
              </span>
            </h2>
            {rec?.explanation?.length ? (
              <ul style={{ margin: '0 0 6px', paddingLeft: 16, fontSize: '0.76rem' }}>
                {rec.explanation.slice(0, 3).map((e) => <li key={e}>{e}</li>)}
              </ul>
            ) : (
              <div className="muted" style={{ fontSize: '0.76rem', marginBottom: 6 }}>
                Operating within expected baseline.
              </div>
            )}
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
              {activeWo && (
                <span className={`badge ${activeWo.status === 'done' || activeWo.status === 'completed' ? 'ok' : activeWo.status === 'scheduled' ? 'warning' : 'critical'}`} data-testid="work-order-created">
                  WO #{activeWo.id}: {activeWo.status}
                </span>
              )}
              {!activeWo && rec?.urgency !== 'normal' && (
                <button type="button" className="btn" disabled={woBusy} onClick={createWo}>
                  {woBusy ? 'Dispatching…' : 'Dispatch Work Order'}
                </button>
              )}
              <button type="button" className="btn" onClick={() => setWoDrawerOpen(true)}>
                View Work Orders
              </button>
              {!presentationMode && (
                <button type="button" className="btn" onClick={() => setDiagDrawerOpen(true)}>
                  Open Diagnostics
                </button>
              )}
            </div>
            {woErr && <div className="alert critical" role="alert" style={{ marginTop: 6 }}>{woErr}</div>}
          </div>
        </div>
      </section>

      {/* 4. Secondary Below-the-Fold Trends & Causal Graph */}
      <section className="dashboard-below-fold" aria-label="Trend charts and causal diagnostics">
        <TelemetryChart
          history={history}
          quality={state.quality}
          qualityExtra={state.quality_extra}
          signalsV2={signalsV2}
          selectedComponent={selectedComponent}
        />

        <div style={{ display: 'grid', gap: 8 }}>
          <RiskRulChart
            history={history}
            rul={selectedObj?.rul || state.rul_hours}
            rulP25={state.rul_p25_h}
            rulReason={selectedObj?.rul?.reason || state.rul_reason}
            rulDisplayMode={selectedObj?.rul?.display_mode || state.rul_display_mode}
            rulReliable={selectedObj?.rul?.reliable ?? state.rul_reliable}
            outOfEnvelopeScore={selectedObj?.rul?.out_of_envelope_score ?? state.out_of_envelope_score}
            rulWideningFactor={selectedObj?.rul?.widening_factor ?? state.rul_widening_factor}
            rulRatePerH={selectedObj?.rul?.rate_per_h ?? state.rul_rate_per_h}
          />

          <ComponentGraphView
            graph={PUMP_GRAPH_V2}
            components={componentsV2}
            rootCause={rootCauseV2}
            causalPath={stateV2?.diagnosis?.causal_path || []}
            primaryComponents={stateV2?.diagnosis?.primary_components || []}
            secondaryComponents={stateV2?.diagnosis?.secondary_components || []}
            selectedId={selectedComponent}
            onSelect={setSelectedComponent}
          />

          <DiagnosisPanel
            diagnosis={state.diagnosis}
            diagnosisV2={stateV2?.diagnosis}
            highLoadNormal={highLoadNormal}
            selectedId={selectedComponent}
            onSelect={setSelectedComponent}
          />

          <AnomalyAlerts alerts={state.alerts} />
        </div>
      </section>

      <WorkOrderDrawer open={woDrawerOpen} onClose={() => setWoDrawerOpen(false)} triggerRefresh={woRefresh} />
      <DiagnosticsDrawer
        open={diagDrawerOpen}
        onClose={() => setDiagDrawerOpen(false)}
        state={state}
        healthMeta={healthMeta}
        history={history}
        modes={modes}
      />
    </main>
  );
}

export default Dashboard;
