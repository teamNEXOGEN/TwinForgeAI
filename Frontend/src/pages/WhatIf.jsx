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
  const rulDelta = r && b && r.rul_hours != null && b.rul_hours != null ? Math.round(r.rul_hours - b.rul_hours) : null;
  const riskDeltaPct = r && b ? Math.round((r.risk - b.risk) * 100) : 0;
  const costDelta = r && b ? r.cost_usd - b.cost_usd : 0;
  const inp = result?.inputs || {};
  const rationaleParts = [];
  if (inp.load_delta_pct) rationaleParts.push(`${inp.load_delta_pct > 0 ? '+' : ''}${inp.load_delta_pct}% load`);
  if (inp.ambient_delta_c) rationaleParts.push(`${inp.ambient_delta_c > 0 ? '+' : ''}${inp.ambient_delta_c} °C ambient`);
  if (inp.delay_maintenance_days) rationaleParts.push(`+${inp.delay_maintenance_days}d PM delay`);
  if (inp.repair_at_h !== null && inp.repair_at_h !== undefined) rationaleParts.push(`repair @ ${inp.repair_at_h}h`);
  const rulDeltaPhrase = rulDelta !== null ? `shifts projected RUL by ${rulDelta >= 0 ? '+' : ''}${rulDelta}h, ` : 'keeps RUL unassigned (no active trend), shifts ';
  const rationaleText = result
    ? `Applying ${rationaleParts.length ? rationaleParts.join(', ') : 'baseline settings'} ${rulDeltaPhrase}failure risk by ${riskDeltaPct >= 0 ? '+' : ''}${riskDeltaPct} pp, and expected lifecycle cost by ${costDelta >= 0 ? '+' : '-'}$${Math.abs(costDelta).toLocaleString()}.`
    : '';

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
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  {result.extrapolating && (
                    <span className="badge warning" data-testid="extrapolating-badge">
                      Extrapolating Beyond Training Envelope
                    </span>
                  )}
                  <span className="muted mono">{responseMs} ms</span>
                </div>
              </h2>
              {result.extrapolating && (
                <div className="extrap-banner" style={{ marginBottom: 10 }}>
                  Operating conditions extend beyond the training envelope; uncertainty bounds are wider under extreme extrapolation.
                </div>
              )}
              <div className="kpis">
                <div className="kpi">
                  <div className="label">RUL</div>
                  <div className="value">{r.rul_hours != null ? formatHours(r.rul_hours) : (result.rul_reason === 'healthy' ? 'Healthy, not estimable' : 'No trend yet')}</div>
                  <div className="sub">baseline {b.rul_hours != null ? formatHours(b.rul_hours) : 'No trend yet'}{rulDelta !== null ? ` (${rulDelta >= 0 ? `+${rulDelta}` : rulDelta} h)` : ''}</div>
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
              <div className="banner-calm" style={{ marginTop: 10 }} data-testid="whatif-rationale">
                {rationaleText}
              </div>
              <div className="btn-row" style={{ marginTop: 12 }}>
                <button type="button" className="btn" onClick={pin}>Pin to compare</button>
              </div>
              <div style={{ marginTop: 12 }}><strong>Recommendation:</strong> {result.recommendation}</div>
              <div className="muted" style={{ marginTop: 8 }}>
                Main factors: {result.factors.map((f) => `${f.name} (${f.weight >= 0 ? '+' : ''}${f.weight})`).join(' · ')}
              </div>
              {result.sensitivity_band && (
                <div className="muted" style={{ marginTop: 8, fontSize: '0.78rem' }} data-testid="whatif-sensitivity">
                  <strong>Sensitivity band (load exponent 2–4, +1–3%/°C):</strong>{' '}
                  Risk {formatPercent(result.sensitivity_band.risk?.min)}–{formatPercent(result.sensitivity_band.risk?.max)} ·{' '}
                  RUL {result.sensitivity_band.rul_hours?.min != null ? `${result.sensitivity_band.rul_hours.min}–${result.sensitivity_band.rul_hours.max} h` : 'No trend'} ·{' '}
                  Cost ${Number(result.sensitivity_band.cost_usd?.min || 0).toLocaleString()}–${Number(result.sensitivity_band.cost_usd?.max || 0).toLocaleString()}
                </div>
              )}
              {Array.isArray(result.assumptions) && result.assumptions.length > 0 && (
                <div className="muted" style={{ marginTop: 8, fontSize: '0.76rem' }} data-testid="whatif-assumptions">
                  <strong>Physics assumptions:</strong> {result.assumptions.join(' · ')}
                </div>
              )}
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
