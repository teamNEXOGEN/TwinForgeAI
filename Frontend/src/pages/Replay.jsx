import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { useTwin } from '../TwinContext.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayTimeline from '../components/ReplayTimeline.jsx';
import EventLog from '../components/EventLog.jsx';
import HealthChart from '../components/HealthChart.jsx';

export default function Replay() {
  const { state, history } = useTwin();
  const [histAudit, setHistAudit] = useState(null);
  const [maintHist, setMaintHist] = useState([]);

  useEffect(() => {
    api.getHistoricalReplay().then(setHistAudit).catch(() => {});
    api.getMaintenanceHistory().then((rows) => Array.isArray(rows) && setMaintHist(rows)).catch(() => {});
  }, []);

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Historical &amp; Controlled Replay</h1>
          <div className="page-sub">
            Reconstruct pump scenarios, inject controlled faults, verify early historical warning lead time, and review service history
          </div>
        </div>
      </div>

      {histAudit?.available && (
        <div className="card" data-testid="historical-replay-audit">
          <h2>
            <span>Historical Failure Reconstruction — Early-Warning Proof</span>
            <span className={`pill ${histAudit.warned_earlier ? 'normal' : 'warning'}`}>
              <span className="dot" aria-hidden="true" />
              {histAudit.warned_earlier ? `Warned ${histAudit.warning_lead_time_h}h Earlier` : 'No Early Warning'}
            </span>
          </h2>
          <div className="kpis">
            <div className="kpi">
              <div className="label">Early Warning Lead</div>
              <div className="value">{histAudit.warning_lead_time_h ?? '–'} h</div>
              <div className="sub">actionable: {histAudit.actionable_before_lead_time ? 'yes' : 'no'}{histAudit.required_lead_time_h != null ? ` (target ${histAudit.required_lead_time_h}h)` : ''}</div>
            </div>
            <div className="kpi">
              <div className="label">Earliest Warning</div>
              <div className="value" style={{ fontSize: '0.95rem' }}>{histAudit.earliest_warning_timestamp || histAudit.first_alert_timestamp || '–'}</div>
              <div className="sub">first twin detection</div>
            </div>
            <div className="kpi">
              <div className="label">Failure Timestamp</div>
              <div className="value" style={{ fontSize: '0.95rem' }}>{histAudit.failure_timestamp || '–'}</div>
              <div className="sub">ground-truth limit</div>
            </div>
            <div className="kpi">
              <div className="label">Target Component</div>
              <div className="value" style={{ fontSize: '1rem' }}>{histAudit.component || 'bearing'}</div>
              <div className="sub">historical failure replay</div>
            </div>
          </div>
        </div>
      )}

      <ReplayTimeline history={history} />
      <HealthChart history={history} />
      <div className="grid cols-2">
        <div className="grid">
          <ReplayControls playing={state?.playing} speed={state?.speed} />
          <ScenarioInjector current={state?.scenario} />
        </div>
        <div className="grid">
          {maintHist.length > 0 && (
            <div className="card" data-testid="maintenance-history-panel">
              <h2>Maintenance &amp; Inspection History</h2>
              <div className="eventlog">
                {maintHist.map((row, idx) => (
                  <div key={`${row.ts}-${idx}`}>
                    <span className="mono muted">{row.ts}</span> · <strong>{row.component}</strong> — {row.work}
                  </div>
                ))}
              </div>
            </div>
          )}
          <EventLog />
        </div>
      </div>
    </main>
  );
}
