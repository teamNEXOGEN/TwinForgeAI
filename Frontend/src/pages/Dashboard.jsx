import { useEffect, useState } from 'react';
import { useTwin } from '../TwinContext.jsx';
import { useRecommendation } from '../hooks/useRecommendation.js';
import { api } from '../api.js';
import LoadingSpinner from '../components/LoadingSpinner.jsx';
import StaleDataBanner from '../components/StaleDataBanner.jsx';
import PumpSchematic from '../components/PumpSchematic.jsx';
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
import { formatNumber, formatPercent } from '../utils/format.js';
import { computePumpHydraulics } from '../utils/pumpMetrics.js';
import '../styles/trip.css';

export function Dashboard() {
  const { state, history, stale, ageMs } = useTwin();
  const { recommendation, decide, pending, decision } = useRecommendation(state?.scenario, state?.episode);
  const [modes, setModes] = useState({});
  const [graph, setGraph] = useState(null);
  const [selectedComp, setSelectedComp] = useState('motor');
  const [woDrawerOpen, setWoDrawerOpen] = useState(false);
  const [woRefresh, setWoRefresh] = useState(0);
  const [auditOpen, setAuditOpen] = useState(false);

  useEffect(() => {
    api.getFailureModes(true).then(setModes).catch(() => {});
    api.getGraph().then(setGraph).catch(() => {});
  }, []);

  if (!state) return <LoadingSpinner label="Connecting to twin…" />;
  const t = state.telemetry || {};
  const exp = state.expected || {};
  const hyd = computePumpHydraulics(t, exp);
  const highLoadNormal = t.load_pct >= 80 && state.status === 'normal';
  const isFallback = Boolean(state.is_fallback || state.engine_mode === 'fallback' || state.engine_mode === 'simulated');
  const riskIsCalibrated = !isFallback && Boolean(state.forecaster_loaded) && state.risk_24h !== null && state.risk_24h !== undefined;
  const displayedRisk = riskIsCalibrated ? state.risk_24h : state.risk;

  return (
    <>
      <StaleDataBanner stale={stale} ageMs={ageMs} />
      <main className="page">
        {state.pump_state === 'tripped' && state.trip && (
          <div className="trip-banner" role="alert" data-testid="trip-banner">
            <strong>{state.trip.kind === 'shutdown' ? 'PUMP SHUT DOWN' : 'PUMP TRIPPED AND STOPPED'}</strong>
            <span>{state.trip.reason}</span>
            <span className="trip-banner-sub">{state.trip.kind === 'shutdown' ? 'Isolate and repair the pump before restart.' : 'Lock out and inspect before restart.'} Use Reset to bring the demo pump back.</span>
          </div>
        )}
        <div className="page-head">
          <div>
            <h1>Centrifugal Water Pump Operations Twin</h1>
            <div className="page-sub">
              Load-conditioned monitoring, causal fault isolation, RUL uncertainty &amp; human-reviewed actions
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {highLoadNormal && (
              <span className="pill normal" data-testid="high-load-envelope">
                <span className="dot" aria-hidden="true" />
                High load within expected envelope
              </span>
            )}
            <ExportReportButton state={state} recommendation={recommendation} />
          </div>
        </div>

        <section className="card tf-hud-card" aria-label="Pump key performance indicators">
          <div className="kpis">
            <div className="kpi">
              <div className="label">Health score</div>
              <div className="value" data-testid="kpi-health">{formatPercent(state.health_score)}</div>
              <div className="sub">component-weighted</div>
            </div>
            <div className="kpi">
              <div className="label">Anomaly score</div>
              <div className="value" data-testid="kpi-anomaly">{formatNumber(state.anomaly_score, 2)}</div>
              <div className="sub">residual vs expected</div>
            </div>
            <div className="kpi">
              <div className="label">Failure risk</div>
              <div className="value" data-testid="kpi-risk">{formatPercent(displayedRisk)}</div>
              <div className="sub">
                {riskIsCalibrated ? (
                  <span className="badge ok" data-testid="calibrated-risk-badge">Calibrated · 24h horizon</span>
                ) : (
                  <span className="badge warning" data-testid="uncalibrated-risk-badge">Heuristic · uncalibrated</span>
                )}
              </div>
            </div>
            <div className="kpi">
              <div className="label">Operating load</div>
              <div className="value">{formatNumber(t.load_pct, 0)}%</div>
              <div className="sub">ambient {formatNumber(t.ambient_temp_c, 0)} °C · {formatNumber(t.speed_rpm, 0)} rpm</div>
            </div>
          </div>

          <div className="duty-strip" aria-label="Centrifugal hydraulic duty point" data-testid="hydraulic-duty-strip">
            <div className="duty-item">
              <span className="label">Total Dynamic Head (ΔP)</span>
              <span className="val">{hyd.deltaP !== null ? `${hyd.deltaP} bar (${hyd.headMeters} m)` : '–'}</span>
              <span className="muted" style={{ fontSize: 11 }}>{hyd.expDeltaP !== null ? `Expected ${hyd.expDeltaP} bar` : 'Hydraulic head'}</span>
            </div>
            <div className="duty-item">
              <span className="label">Flow vs Expected</span>
              <span className="val">{t.flow_m3h !== undefined ? `${formatNumber(t.flow_m3h, 1)} m³/h` : '–'}</span>
              <span className="muted" style={{ fontSize: 11 }}>
                {hyd.flowDeviationPct !== null ? `${hyd.flowDeviationPct >= 0 ? '+' : ''}${hyd.flowDeviationPct}% vs duty curve` : 'BEP tracking'}
              </span>
            </div>
            <div className="duty-item">
              <span className="label">NPSH / Suction Margin</span>
              <span className="val" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span>{t.suction_pressure_bar !== undefined ? `${formatNumber(t.suction_pressure_bar, 2)} bar` : '–'}</span>
                <span className={`badge ${hyd.npshTone}`}>{hyd.npshStatus}</span>
              </span>
              <span className="muted" style={{ fontSize: 11 }}>Cavitation threshold check</span>
            </div>
            <div className="duty-item">
              <span className="label">Est. Hydraulic Power</span>
              <span className="val">{hyd.hydraulicPowerKw !== null ? `${hyd.hydraulicPowerKw} kW` : '–'}</span>
              <span className="muted" style={{ fontSize: 11 }}>P_hyd = Q · ΔP</span>
            </div>
          </div>
        </section>

        <PumpSchematic
          components={state.components}
          telemetry={t}
          history={history}
          status={state.status}
          rootCause={state.diagnosis?.component}
          selectedId={selectedComp}
          rulHours={state.rul_hours}
          rulReason={state.rul_reason}
          tripped={state.pump_state === 'tripped'}
          tripKind={state.trip?.kind}
          onSelect={setSelectedComp}
        />

        <div className="grid cols-3">
          <div className="grid">
            <ComponentTiles
              components={state.components}
              selectedId={selectedComp}
              onSelect={setSelectedComp}
            />
            <AnomalyAlerts alerts={state.alerts} />
            <DiagnosisPanel diagnosis={state.diagnosis} highLoadNormal={highLoadNormal} />
          </div>
          <div className="grid">
            <TelemetryChart history={history} quality={state.quality} qualityExtra={state.quality_extra} />
            <HydraulicCurveChart telemetry={t} expected={exp} />
            <RiskRulChart history={history} rul={state.rul_hours} rulP25={state.rul_p25_h} rulReason={state.rul_reason} />
          </div>
          <div className="grid">
            <RecommendationCard
              recommendation={recommendation}
              onDecide={decide}
              pending={pending}
              decision={decision}
              onOpenQueue={() => setWoDrawerOpen(true)}
              onWorkOrderCreated={() => {
                setWoRefresh((n) => n + 1);
                setWoDrawerOpen(true);
              }}
            />
            <AgentTracePanel />
            <ReplayControls playing={state.playing} speed={state.speed} />
            <ScenarioInjector current={state.scenario} />
          </div>
        </div>

        <WorkOrderDrawer open={woDrawerOpen} onClose={() => setWoDrawerOpen(false)} triggerRefresh={woRefresh} />

        <div className="card">
          <h2>
            <span>Engineering Diagnostics, Causal Graph &amp; Audit Log</span>
            <div className="btn-row">
              <button type="button" className="btn" onClick={() => setWoDrawerOpen((v) => !v)} data-testid="toggle-wo-drawer">
                {woDrawerOpen ? 'Hide Work Orders' : 'Work Order Queue'}
              </button>
              <button type="button" className="btn" onClick={() => setAuditOpen((v) => !v)} data-testid="toggle-audit-drawer">
                {auditOpen ? 'Collapse Diagnostics' : 'Expand Graph, Fault Signatures & Logs'}
              </button>
            </div>
          </h2>
          {auditOpen && (
            <div className="grid cols-2" style={{ marginTop: 12 }}>
              <div className="grid">
                <HealthChart history={history} />
                <ComponentGraphView graph={graph} components={state.components} rootCause={state.diagnosis?.component} />
              </div>
              <div className="grid">
                <FailureModePanel modes={modes} active={state.diagnosis?.failure_mode} />
                <EventLog />
              </div>
            </div>
          )}
        </div>
      </main>
    </>
  );
}

export default Dashboard;
