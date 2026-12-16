import { useEffect, useState } from 'react';
import { useTwin } from '../TwinContext.jsx';
import { useRecommendation } from '../hooks/useRecommendation.js';
import { api } from '../api.js';
import LoadingSpinner from '../components/LoadingSpinner.jsx';
import StaleDataBanner from '../components/StaleDataBanner.jsx';
import PumpSchematic from '../components/PumpSchematic.jsx';
import ComponentTiles from '../components/ComponentTiles.jsx';
import TelemetryChart from '../components/TelemetryChart.jsx';
import HealthChart from '../components/HealthChart.jsx';
import RiskRulChart from '../components/RiskRulChart.jsx';
import AnomalyAlerts from '../components/AnomalyAlerts.jsx';
import DiagnosisPanel from '../components/DiagnosisPanel.jsx';
import RecommendationCard from '../components/RecommendationCard.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import EventLog from '../components/EventLog.jsx';
import FailureModePanel from '../components/FailureModePanel.jsx';
import ComponentGraphView from '../components/ComponentGraphView.jsx';
import ExportReportButton from '../components/ExportReportButton.jsx';
import { formatNumber, formatPercent } from '../utils/format.js';

export default function Dashboard() {
  const { state, history, stale, ageMs } = useTwin();
  const { recommendation, decide, pending, decision } = useRecommendation();
  const [modes, setModes] = useState({});
  const [graph, setGraph] = useState(null);
  useEffect(() => {
    api.getFailureModes().then(setModes).catch(() => {});
    api.getGraph().then(setGraph).catch(() => {});
  }, []);

  if (!state) return <LoadingSpinner label="Connecting to twin…" />;
  const t = state.telemetry;
  return (
    <>
      <StaleDataBanner stale={stale} ageMs={ageMs} />
      <main className="page">
        <section className="card">
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}><ExportReportButton state={state} recommendation={recommendation} /></div>
          <div className="kpis">
            <div className="kpi"><div className="label">Health score</div><div className="value" data-testid="kpi-health">{formatPercent(state.health_score)}</div><div className="sub">component-weighted</div></div>
            <div className="kpi"><div className="label">Anomaly score</div><div className="value" data-testid="kpi-anomaly">{formatNumber(state.anomaly_score, 2)}</div><div className="sub">residual vs expected</div></div>
            <div className="kpi"><div className="label">Failure risk</div><div className="value" data-testid="kpi-risk">{formatPercent(state.risk)}</div><div className="sub">calibrated</div></div>
            <div className="kpi"><div className="label">Operating load</div><div className="value">{formatNumber(t.load_pct, 0)}%</div><div className="sub">ambient {formatNumber(t.ambient_temp_c, 0)} °C · {formatNumber(t.speed_rpm, 0)} rpm</div></div>
          </div>
        </section>
        <div className="grid cols-3">
          <div className="grid">
            <PumpSchematic components={state.components} />
            <ComponentTiles components={state.components} />
          </div>
          <div className="grid">
            <TelemetryChart history={history} quality={state.quality} />
            <HealthChart history={history} />
            <RiskRulChart history={history} rul={state.rul_hours} />
          </div>
          <div className="grid">
            <AnomalyAlerts alerts={state.alerts} />
            <DiagnosisPanel diagnosis={state.diagnosis} />
            <RecommendationCard recommendation={recommendation} onDecide={decide} pending={pending} decision={decision} />
          </div>
        </div>
        <div className="grid cols-2">
          <div className="grid">
            <ScenarioInjector current={state.scenario} />
            <ReplayControls playing={state.playing} speed={state.speed} />
          </div>
          <div className="grid">
            <ComponentGraphView graph={graph} components={state.components} rootCause={state.diagnosis?.component} />
            <FailureModePanel modes={modes} active={state.diagnosis?.failure_mode} />
            <EventLog />
          </div>
        </div>
      </main>
    </>
  );
}
