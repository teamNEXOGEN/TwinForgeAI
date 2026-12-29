import { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import { useTwin } from '../TwinContext.jsx';
import { useRecommendation } from '../hooks/useRecommendation.js';
import { api } from '../api.js';
import LoadingSpinner from '../components/LoadingSpinner.jsx';
import StaleDataBanner from '../components/StaleDataBanner.jsx';
import ComponentTiles from '../components/ComponentTiles.jsx';
import TelemetryChart from '../components/TelemetryChart.jsx';
import HydraulicCurveChart from '../components/HydraulicCurveChart.jsx';
import HealthChart from '../components/HealthChart.jsx';
import RiskRulChart from '../components/RiskRulChart.jsx';
import AnomalyAlerts from '../components/AnomalyAlerts.jsx';
import DiagnosisPanel from '../components/DiagnosisPanel.jsx';
import RecommendationCard from '../components/RecommendationCard.jsx';
import WorkOrderDrawer from '../components/WorkOrderDrawer.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import EventLog from '../components/EventLog.jsx';
import FailureModePanel from '../components/FailureModePanel.jsx';
import ComponentGraphView from '../components/ComponentGraphView.jsx';
import AgentTracePanel from '../components/AgentTracePanel.jsx';
import ExportReportButton from '../components/ExportReportButton.jsx';
import { formatHours, formatNumber, formatPercent } from '../utils/format.js';
import { computePumpHydraulics } from '../utils/pumpMetrics.js';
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

export function Dashboard({ presentationMode = false } = {}) {
  const {
    state,
    stateV2,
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
  const [woRefresh, setWoRefresh] = useState(0);
  const [rightTab, setRightTab] = useState('controls');
  const [calBusy, setCalBusy] = useState(false);
  const [calFeedback, setCalFeedback] = useState(null);

  const handleCalibrate = async () => {
    setCalBusy(true);
    setCalFeedback(null);
    try {
      const res = await api.calibrate({});
      const loadStr = Array.isArray(res?.load_range)
        ? `${Number(res.load_range[0]).toFixed(1)}–${Number(res.load_range[1]).toFixed(1)}% load`
        : 'calibrated envelope';
      setCalFeedback({ ok: true, message: `Calibrated on ${res?.sample_count ?? '–'} samples (${loadStr}).` });
    } catch (e) {
      setCalFeedback({ ok: false, message: e?.message || 'Calibration refused.' });
    } finally {
      setCalBusy(false);
    }
  };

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

  if (!state) return <LoadingSpinner label="Connecting to twin…" />;

  const t = state.telemetry || {};
  const exp = state.expected || {};
  const hyd = computePumpHydraulics(t, exp);
  const highLoadNormal = t.load_pct >= 80 && state.status === 'normal';
  const isFallback = Boolean(state.is_fallback || state.engine_mode === 'fallback' || state.engine_mode === 'simulated');
  const riskIsCalibrated = !isFallback && Boolean(state.forecaster_loaded) && state.risk_24h !== null && state.risk_24h !== undefined;
  const displayedRisk = riskIsCalibrated ? state.risk_24h : state.risk;

  const selectedObj = componentsV2.find((c) => c.id === selectedComponent) || componentsV2[0] || null;
  const schematicSelectedId = COMPONENT_META_V2[selectedComponent]?.schematicId || 'motor';
  const rootCauseV2 = stateV2?.diagnosis?.verdict === 'asset'
    ? (stateV2?.diagnosis?.top3?.[0]?.component || stateV2?.diagnosis?.causal_path?.[0] || null)
    : (state.diagnosis?.component || null);
  const schematicRootCause = rootCauseV2 ? (COMPONENT_META_V2[rootCauseV2]?.schematicId || rootCauseV2) : null;

  const handleSelectSchematic = (schId) => {
    if (!schId) return;
    const mapped = SCHEMATIC_TO_V2_DEFAULT[schId] || schId;
    setSelectedComponent(mapped);
  };

  const selectedRul = selectedObj?.rul || state.rul_hours;
  const selectedRulText = selectedRul?.p50 != null
    ? `${formatHours(selectedRul.p50)} (${formatHours(selectedRul.p10)}–${formatHours(selectedRul.p90)})`
    : (selectedRul?.display_mode === 'withheld' || selectedRul?.reliable === false || selectedRul?.reason === 'not_reliable'
      ? 'RUL not reliable'
      : (selectedRul?.display_mode === 'lower_bound' && selectedRul?.p10 != null
        ? `RUL >= ${formatHours(selectedRul.p10)} (lower bound)`
        : (selectedRul?.display_mode === 'trend' || selectedRul?.reason === 'beyond_training_range'
          ? 'Beyond training range (trend)'
          : (selectedRul?.reason === 'healthy' ? 'Healthy, not estimable' : 'No trend yet'))));

  return (
    <>
      <StaleDataBanner stale={stale} ageMs={ageMs} />
      <main className="page page-v2-cockpit">
        {state.pump_state === 'tripped' && state.trip && (
          <div className="trip-banner" role="alert" data-testid="trip-banner">
            <strong>{state.trip.kind === 'shutdown' ? 'PUMP SHUT DOWN' : 'PUMP TRIPPED AND STOPPED'}</strong>
            <span>{state.trip.reason}</span>
            <span className="trip-banner-sub">
              {state.trip.kind === 'shutdown' ? 'Isolate and repair the pump before restart.' : 'Lock out and inspect before restart.'} Use Reset to bring the demo pump back.
            </span>
          </div>
        )}

        <div className="page-head">
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
            <h1>Centrifugal Water Pump Operations Twin</h1>
            <span className="muted dev-only" style={{ fontSize: '0.78rem' }} data-testid="api-v2-dev-tag">
              API v2 · {componentsV2.length} components · {signalsV2.length || 9} signals
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            {highLoadNormal && (
              <span className="pill normal" data-testid="high-load-envelope">
                <span className="dot" aria-hidden="true" />
                High load nominal
              </span>
            )}
            <button type="button" className="btn dev-only" onClick={() => setWoDrawerOpen((v) => !v)} data-testid="toggle-wo-drawer">
              {woDrawerOpen ? 'Hide Work Orders' : 'Work Orders'}
            </button>
            <ExportReportButton state={state} recommendation={recommendation} />
          </div>
        </div>

        <div className="cockpit-hero-3d" data-testid="cockpit-hero-3d">
          <Suspense
            fallback={
              <div className="card tf-compact-card" data-testid="schematic-loading">
                <h2>Pump Digital Twin (3D)</h2>
                <div className="muted">Loading lazy 3D schematic…</div>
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

        <WorkOrderDrawer open={woDrawerOpen} onClose={() => setWoDrawerOpen(false)} triggerRefresh={woRefresh} />

        <section className="card tf-hud-card cockpit-hud" aria-label="Pump key performance indicators">
          <div className="kpis">
            <div className="kpi">
              <div className="label">Health score</div>
              <div className="value" data-testid="kpi-health">{formatPercent(state.health_score)}</div>
              <div className="sub">min across {componentsV2.length} nodes</div>
            </div>
            <div className="kpi">
              <div className="label">Anomaly score</div>
              <div className="value" data-testid="kpi-anomaly">{formatNumber(state.anomaly_score, 2)}</div>
              <div className="sub">load-conditioned z</div>
            </div>
            <div className="kpi">
              <div className="label">Failure risk</div>
              <div className="value" data-testid="kpi-risk">{formatPercent(displayedRisk)}</div>
              <div className="sub">
                {riskIsCalibrated ? (
                  <span className="badge ok" data-testid="calibrated-risk-badge">Calibrated · 24h</span>
                ) : (
                  <span className="badge warning" data-testid="uncalibrated-risk-badge">Heuristic · uncalibrated</span>
                )}
              </div>
            </div>
            <div className="kpi">
              <div className="label">Operating load</div>
              <div className="value">{formatNumber(t.load_pct, 0)}%</div>
              <div className="sub">amb {formatNumber(t.ambient_temp_c, 0)} °C · {formatNumber(t.speed_rpm, 0)} rpm</div>
            </div>
            <div className="kpi">
              <div className="label">Selected: {selectedObj?.name || selectedComponent}</div>
              <div className="value" style={{ fontSize: '0.96rem', paddingTop: 4 }} data-testid="kpi-selected-rul">
                {selectedRulText}
              </div>
              <div className="sub">component health {formatPercent(selectedObj?.healthFrac)}</div>
            </div>
          </div>

          <div className="duty-strip" aria-label="Centrifugal hydraulic duty point" data-testid="hydraulic-duty-strip">
            <div className="duty-item">
              <span className="label">Total Dynamic Head (ΔP)</span>
              <span className="val">{hyd.deltaP !== null ? `${hyd.deltaP} bar (${hyd.headMeters} m)` : '–'}</span>
            </div>
            <div className="duty-item">
              <span className="label">Flow vs Expected</span>
              <span className="val">
                {t.flow_m3h != null ? `${formatNumber(t.flow_m3h, 1)} m³/h` : '–'}
                {hyd.flowDeviationPct !== null ? ` (${hyd.flowDeviationPct >= 0 ? '+' : ''}${hyd.flowDeviationPct}%)` : ''}
              </span>
            </div>
            <div className="duty-item">
              <span className="label">NPSH / Suction Margin</span>
              <span className="val" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span>{t.suction_pressure_bar != null ? `${formatNumber(t.suction_pressure_bar, 2)} bar` : '–'}</span>
                <span className={`badge ${hyd.npshTone}`}>{hyd.npshStatus}</span>
              </span>
            </div>
            <div className="duty-item">
              <span className="label">Est. Hydraulic Power</span>
              <span className="val">{hyd.hydraulicPowerKw !== null ? `${hyd.hydraulicPowerKw} kW` : '–'}</span>
            </div>
          </div>
        </section>

        <div className="cockpit-grid">
          <div className="cockpit-col">
            <ComponentTiles
              components={componentsV2}
              selectedId={selectedComponent}
              onSelect={setSelectedComponent}
            />

            <AnomalyAlerts alerts={state.alerts} />
          </div>

          <div className="cockpit-col">
            <TelemetryChart
              history={history}
              quality={state.quality}
              qualityExtra={state.quality_extra}
              signalsV2={signalsV2}
              selectedComponent={selectedComponent}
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
          </div>

          <div className="cockpit-col">
            <DiagnosisPanel
              diagnosis={state.diagnosis}
              diagnosisV2={stateV2?.diagnosis}
              highLoadNormal={highLoadNormal}
              selectedId={selectedComponent}
              onSelect={setSelectedComponent}
            />

            <RecommendationCard
              recommendation={recommendation}
              onDecide={decide}
              pending={pending}
              decision={decision}
              decideError={decideError}
              selectedComponent={selectedComponent}
              onOpenQueue={() => setWoDrawerOpen(true)}
              onWorkOrderCreated={() => {
                setWoRefresh((n) => n + 1);
                setWoDrawerOpen(true);
              }}
            />

            {!presentationMode && (
              <div className="card tf-compact-card cockpit-tools-card dev-only" data-testid="cockpit-tools-card">
              <h2>
                <span>Control &amp; Diagnostics</span>
                <div className="btn-row" role="tablist" aria-label="Control and diagnostics tabs">
                  {[
                    { id: 'controls', label: 'Controls' },
                    { id: 'hydraulics', label: 'Hydraulics' },
                    { id: 'agents', label: 'Agents' },
                    { id: 'audit', label: 'Modes & Logs' },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={rightTab === tab.id}
                      className={`chip ${rightTab === tab.id ? 'on' : ''}`}
                      onClick={() => setRightTab(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </h2>

              {rightTab === 'controls' && (
                <div style={{ display: 'grid', gap: 8 }}>
                  <ReplayControls playing={state.playing} speed={state.speed} />
                  <ScenarioInjector current={state.scenario} />
                  <div
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 8,
                      paddingTop: 6,
                      borderTop: '1px solid var(--border-subtle, rgba(148,163,184,0.18))',
                    }}
                    data-testid="calibration-control-row"
                  >
                    <div className="muted" style={{ fontSize: '0.8rem' }}>
                      {state.calibrated && state.calibration ? (
                        <span>
                          Calibrated · {state.calibration.sample_count} samples
                          {Array.isArray(state.calibration.load_range)
                            ? ` · load ${Number(state.calibration.load_range[0]).toFixed(0)}–${Number(state.calibration.load_range[1]).toFixed(0)}%`
                            : ''}
                          {Array.isArray(state.calibration.ambient_range)
                            ? ` · amb ${Number(state.calibration.ambient_range[0]).toFixed(0)}–${Number(state.calibration.ambient_range[1]).toFixed(0)} °C`
                            : ''}
                        </span>
                      ) : (
                        <span>Asset baseline: Not calibrated (using offline reference)</span>
                      )}
                      {state.outside_calibrated_envelope && (
                        <div className="warning" style={{ marginTop: 2 }} data-testid="dashboard-outside-envelope-note">
                          Outside calibrated envelope
                          {Array.isArray(state.envelope_warnings) && state.envelope_warnings.length > 0
                            ? `: ${state.envelope_warnings.join('; ')}`
                            : ''}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      className="btn"
                      onClick={handleCalibrate}
                      disabled={calBusy}
                      data-testid="calibrate-asset-btn"
                    >
                      {calBusy ? 'Calibrating…' : 'Calibrate Asset'}
                    </button>
                  </div>
                  {calFeedback && (
                    <div
                      className={`alert ${calFeedback.ok ? 'normal' : 'warning'}`}
                      role="status"
                      style={{ margin: 0, padding: '6px 10px', fontSize: '0.82rem' }}
                      data-testid="calibrate-feedback"
                    >
                      {calFeedback.message}
                    </div>
                  )}
                </div>
              )}
              {rightTab === 'hydraulics' && (
                <div style={{ display: 'grid', gap: 8 }}>
                  <HydraulicCurveChart telemetry={t} expected={exp} />
                  <HealthChart history={history} />
                </div>
              )}
              {rightTab === 'agents' && <AgentTracePanel />}
              {rightTab === 'audit' && (
                <div style={{ display: 'grid', gap: 8 }}>
                  <FailureModePanel modes={modes} active={state.diagnosis?.failure_mode} />
                  <EventLog />
                </div>
              )}
              </div>
            )}
          </div>
        </div>
      </main>
    </>
  );
}

export default Dashboard;
