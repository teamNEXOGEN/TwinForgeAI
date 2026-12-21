import { useState } from 'react';
import { useWhatIf } from '../hooks/useWhatIf.js';
import WhatIfPanel from '../components/WhatIfPanel.jsx';
import WhatIfChart from '../components/WhatIfChart.jsx';
import ScenarioCompare from '../components/ScenarioCompare.jsx';
import { formatHours, formatPercent } from '../utils/format.js';

export default function WhatIf() {
  const { result, loading, error, responseMs, run } = useWhatIf();
  const [pinned, setPinned] = useState([]);
  const pin = () => setPinned((p) => [...p, { ...result, id: `run-${Date.now()}-${p.length}` }].slice(-4));
  const r = result?.result;
  const b = result?.baseline;
  const rulDelta = r && b ? Math.round(r.rul_hours - b.rul_hours) : 0;

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Counterfactual What-If Simulator (Challenge A3)</h1>
          <div className="page-sub">
            Test centrifugal pump load, ambient heat, and maintenance-delay scenarios safely on twin state copies without mutating live telemetry
          </div>
        </div>
      </div>

      <div className="grid cols-2">
        <WhatIfPanel onRun={run} loading={loading} />
        <div className="grid">
          {error && <div className="alert critical" role="alert">{error.message}</div>}
          {!result && !error && <div className="card muted">Adjust the levers or select a preset and run a simulation to estimate pump RUL, risk, downtime, and maintenance cost.</div>}
          {result && (
            <div className="card" data-testid="whatif-result">
              <h2>
                <span>Outcome vs baseline</span>
                <span className="muted mono">{responseMs} ms</span>
              </h2>
              <div className="kpis">
                <div className="kpi">
                  <div className="label">RUL</div>
                  <div className="value">{formatHours(r.rul_hours)}</div>
                  <div className="sub">baseline {formatHours(b.rul_hours)} ({rulDelta >= 0 ? `+${rulDelta}` : rulDelta} h)</div>
                </div>
                <div className="kpi">
                  <div className="label">Risk</div>
                  <div className="value">{formatPercent(r.risk)}</div>
                  <div className="sub">baseline {formatPercent(b.risk)}</div>
                </div>
                <div className="kpi">
                  <div className="label">Downtime</div>
                  <div className="value">{r.downtime_hours} h</div>
                  <div className="sub">baseline {b.downtime_hours} h</div>
                </div>
                <div className="kpi">
                  <div className="label">Cost</div>
                  <div className="value">${r.cost_usd.toLocaleString()}</div>
                  <div className="sub">baseline ${b.cost_usd.toLocaleString()}</div>
                </div>
                {result.downtime_avoided_h !== undefined && (
                  <div className="kpi">
                    <div className="label">Downtime avoided</div>
                    <div className="value">{result.downtime_avoided_h} h</div>
                    <div className="sub">vs unplanned failure</div>
                  </div>
                )}
                {result.net_savings_usd !== undefined && (
                  <div className="kpi">
                    <div className="label">Cost avoided</div>
                    <div className="value">${Number(result.net_savings_usd).toLocaleString()}</div>
                    <div className="sub">proactive vs failure</div>
                  </div>
                )}
              </div>
              <div className="btn-row" style={{ marginTop: 12 }}>
                <button type="button" className="btn" onClick={pin}>Pin to compare</button>
              </div>
              <div style={{ marginTop: 12 }}><strong>Recommendation:</strong> {result.recommendation}</div>
              <div className="muted" style={{ marginTop: 8 }}>
                Main factors: {result.factors.map((f) => `${f.name} (${f.weight >= 0 ? '+' : ''}${f.weight})`).join(' · ')}
              </div>
            </div>
          )}
        </div>
      </div>

      {result && <WhatIfChart trajectory={result.trajectory} />}
      <ScenarioCompare
        runs={pinned}
        onRemove={(id) => setPinned((p) => p.filter((item) => item.id !== id))}
        onClear={() => setPinned([])}
      />
    </main>
  );
}
