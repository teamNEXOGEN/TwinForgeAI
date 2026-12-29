import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api.js';
import { useWhatIf } from '../hooks/useWhatIf.js';
import WhatIfPanel from '../components/WhatIfPanel.jsx';
import WhatIfChart from '../components/WhatIfChart.jsx';
import ScenarioCompare from '../components/ScenarioCompare.jsx';
import { formatHours, formatPercent } from '../utils/format.js';

function formatSigned(val, unit = '', prefix = '') {
  if (val === 0) return `${prefix}0${unit}`;
  return val > 0 ? `+${prefix}${val}${unit}` : `-${prefix}${Math.abs(val)}${unit}`;
}

export default function WhatIf() {
  const { result, loading, error, responseMs, run } = useWhatIf();
  const [pinned, setPinned] = useState([]);

  // Run baseline counterfactual on mount so sensitivity & assumptions are visible without clicking.
  useEffect(() => {
    run({ load_delta_pct: 0, ambient_delta_c: 0, delay_maintenance_days: 0 });
  }, [run]);

  // Execute and pin three PS 4.5 counterfactual futures when triggered from Guided Tour
  useEffect(() => {
    const handler = async () => {
      const futures = [
        { load_delta_pct: 30, ambient_delta_c: 0, delay_maintenance_days: 0 },
        { load_delta_pct: 25, ambient_delta_c: 12, component: 'bearings', extra_damage_pct: 25, delay_maintenance_days: 0 },
        { load_delta_pct: 0, ambient_delta_c: 0, delay_maintenance_days: 0, repair_at_h: 24 },
      ];
      try {
        const resList = await Promise.all(futures.map((p) => api.runWhatIf(p)));
        setPinned(resList.map((res, idx) => ({ ...res, id: `tour-whatif-${Date.now()}-${idx}` })).slice(-4));
        await run(futures[2]);
      } catch {
        /* surface errors via normal panel flow */
      }
    };
    window.addEventListener('twinforge:run-three-whatifs', handler);
    return () => window.removeEventListener('twinforge:run-three-whatifs', handler);
  }, [run]);

  const pin = () => {
    if (!result) return;
    setPinned((p) => [...p, { ...result, id: `run-${Date.now()}-${p.length}` }].slice(-4));
  };

  const r = result?.result;
  const b = result?.baseline;
  const rulDelta = r && b && r.rul_hours != null && b.rul_hours != null ? Math.round(r.rul_hours - b.rul_hours) : null;
  const riskDeltaPct = r && b ? Math.round((r.risk - b.risk) * 100) : 0;
  const downtimeDelta = r && b ? Number((r.downtime_hours - b.downtime_hours).toFixed(1)) : 0;
  const costDelta = r && b ? r.cost_usd - b.cost_usd : 0;

  const inp = result?.inputs || {};
  const rationaleParts = [];
  if (inp.load_delta_pct) rationaleParts.push(`${inp.load_delta_pct > 0 ? '+' : ''}${inp.load_delta_pct}% load`);
  if (inp.ambient_delta_c) rationaleParts.push(`${inp.ambient_delta_c > 0 ? '+' : ''}${inp.ambient_delta_c} °C ambient`);
  if (inp.extra_damage_pct) rationaleParts.push(`+${inp.extra_damage_pct}% damage`);
  if (inp.delay_maintenance_days) rationaleParts.push(`+${inp.delay_maintenance_days}d PM delay`);
  if (inp.repair_at_h !== null && inp.repair_at_h !== undefined) rationaleParts.push(`repair @ ${inp.repair_at_h}h`);
  const rulDeltaPhrase = rulDelta !== null ? `shifts projected RUL by ${rulDelta >= 0 ? '+' : ''}${rulDelta}h, ` : 'keeps RUL unassigned (no active trend), shifts ';
  const rationaleText = result
    ? `Applying ${rationaleParts.length ? rationaleParts.join(', ') : 'baseline settings'} ${rulDeltaPhrase}failure risk by ${riskDeltaPct >= 0 ? '+' : ''}${riskDeltaPct} pp, downtime by ${formatSigned(downtimeDelta, 'h')}, and expected lifecycle cost by ${costDelta >= 0 ? '+' : '-'}$${Math.abs(costDelta).toLocaleString()}.`
    : '';

  const optCurve = result?.optimizer_curve;
  const optPoints = optCurve?.points || [];
  const optimalPt = optPoints.find((pt) => pt.repair_at_h === optCurve?.optimal_repair_at_h);
  const chosenPt = optCurve?.chosen_repair_at_h != null
    ? optPoints.find((pt) => pt.repair_at_h === optCurve.chosen_repair_at_h)
    : null;

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Counterfactual What-If Simulator (Challenge A3)</h1>
          <div className="page-sub">
            Test centrifugal pump load, ambient heat, extra damage, and repair timing safely on twin copies without mutating live telemetry
          </div>
        </div>
      </div>

      <div className="grid cols-2">
        <WhatIfPanel onRun={run} loading={loading} error={error} />
        <div className="grid" data-testid="decision-rail">
          {error && <div className="alert critical" role="alert">{error.message}</div>}
          {loading && !result && (
            <div className="card" data-testid="whatif-loading">
              <h2>Running initial counterfactual baseline…</h2>
              <progress aria-label="Loading what-if baseline" style={{ inlineSize: '100%' }} />
            </div>
          )}
          {result && (
            <div className="card" data-testid="whatif-result">
              <h2>
                <span>Decision rail · Outcome vs baseline</span>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  {result.extrapolating && (
                    <span className="badge warning" data-testid="extrapolating-badge">
                      Extrapolating Beyond Training Envelope
                    </span>
                  )}
                  <span className="muted mono">{responseMs != null ? `${responseMs} ms` : `${result.compute_ms} ms`}</span>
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
                  <div className="sub">baseline {b.rul_hours != null ? formatHours(b.rul_hours) : 'No trend yet'}{rulDelta !== null ? ` (${formatSigned(rulDelta, 'h')})` : ''}</div>
                </div>
                <div className="kpi">
                  <div className="label">Risk</div>
                  <div className="value">{formatPercent(r.risk)}</div>
                  <div className="sub">baseline {formatPercent(b.risk)} ({formatSigned(riskDeltaPct, ' pp')})</div>
                </div>
                <div className="kpi">
                  <div className="label">Downtime (Δ vs base)</div>
                  <div className="value">{r.downtime_hours} h <span className="muted" style={{ fontSize: '0.8rem' }}>({formatSigned(downtimeDelta, 'h')})</span></div>
                  <div className="sub">baseline {b.downtime_hours} h</div>
                </div>
                <div className="kpi">
                  <div className="label">Cost (Δ vs base)</div>
                  <div className="value">${r.cost_usd.toLocaleString()} <span className="muted" style={{ fontSize: '0.8rem' }}>({costDelta >= 0 ? `+$${costDelta.toLocaleString()}` : `-$${Math.abs(costDelta).toLocaleString()}`})</span></div>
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

              <div className="btn-row" style={{ marginTop: 12, alignItems: 'center' }}>
                <button type="button" className="btn" onClick={pin}>Pin to compare</button>
                <span className="muted" style={{ fontSize: '0.78rem' }}>{pinned.length}/4 scenarios pinned</span>
              </div>

              <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span><strong>Recommendation:</strong> {result.recommendation}</span>
                {result.act_by_hours !== null && result.act_by_hours !== undefined && (
                  <span className="badge warning mono" data-testid="whatif-act-by">
                    {result.act_by_hours <= 0
                      ? 'Act now (0h)'
                      : `Act within ${Number.isInteger(Number(result.act_by_hours)) ? Number(result.act_by_hours) : Number(result.act_by_hours).toFixed(1)} h`}
                  </span>
                )}
              </div>
              <div className="muted" style={{ marginTop: 8 }}>
                Main factors: {(result.factors || []).map((f) => `${f.name} (${f.weight >= 0 ? '+' : ''}${f.weight})`).join(' · ')}
              </div>

              {result.sensitivity_band && (
                <div className="muted" style={{ marginTop: 8, fontSize: '0.8rem' }} data-testid="whatif-sensitivity">
                  <strong>Sensitivity band (load exponent 2–4, +1–3%/°C):</strong>{' '}
                  Risk {formatPercent(result.sensitivity_band.risk?.min)}–{formatPercent(result.sensitivity_band.risk?.max)} ·{' '}
                  RUL {result.sensitivity_band.rul_hours?.min != null ? `${result.sensitivity_band.rul_hours.min}–${result.sensitivity_band.rul_hours.max} h` : 'No trend'} ·{' '}
                  Cost ${Number(result.sensitivity_band.cost_usd?.min || 0).toLocaleString()}–${Number(result.sensitivity_band.cost_usd?.max || 0).toLocaleString()}
                </div>
              )}

              {Array.isArray(result.assumptions) && result.assumptions.length > 0 && (
                <div style={{ marginTop: 10 }} data-testid="whatif-assumptions">
                  <div className="muted" style={{ fontSize: '0.78rem', fontWeight: 600 }}>Assumptions</div>
                  <ul className="muted" style={{ fontSize: '0.76rem', margin: '4px 0 0 16px', padding: 0 }}>
                    {result.assumptions.map((a, idx) => (
                      <li key={idx}>{a}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {result && (
        <div className="grid cols-2" style={{ marginTop: 16 }}>
          <WhatIfChart trajectory={result.trajectory} sensitivityBand={result.sensitivity_band} />
          <figure className="card" style={{ margin: 0 }} data-testid="optimizer-curve-card">
            <h2>Optimizer curve (Cost vs repair time)</h2>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={optPoints} margin={{ top: 8, right: 16, left: 4, bottom: 0 }}>
                <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
                <XAxis dataKey="repair_at_h" stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(h) => `${h}h`} />
                <YAxis stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(c) => `$${c >= 1000 ? `${(c / 1000).toFixed(0)}k` : c}`} />
                <Tooltip
                  contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
                  labelFormatter={(h) => `Repair @ ${h}h`}
                  formatter={(val, name) => (name === 'Expected cost' ? [`$${Number(val).toLocaleString()}`, name] : [val, name])}
                />
                <Legend />
                <ReferenceLine x={optCurve?.lead_time_h ?? 12} stroke="#8a94a6" strokeDasharray="4 4" label={{ value: 'Lead time', fill: '#8a94a6', fontSize: 10, position: 'insideTopRight' }} />
                <Line type="monotone" dataKey="expected_cost_usd" name="Expected cost" stroke="#38bdf8" strokeWidth={2} dot={false} isAnimationActive={false} />
                {optimalPt && (
                  <ReferenceDot
                    x={optimalPt.repair_at_h}
                    y={optimalPt.expected_cost_usd}
                    r={6}
                    fill="#22e5a8"
                    stroke="#041322"
                    strokeWidth={2}
                    label={{ value: `Optimal (${optimalPt.repair_at_h}h)`, fill: '#22e5a8', fontSize: 10, position: 'top' }}
                  />
                )}
                {chosenPt && (
                  <ReferenceDot
                    x={chosenPt.repair_at_h}
                    y={chosenPt.expected_cost_usd}
                    r={7}
                    fill="#f0a02b"
                    stroke="#ffffff"
                    strokeWidth={2}
                    label={{ value: `Chosen (${chosenPt.repair_at_h}h)`, fill: '#f0a02b', fontSize: 10, position: 'bottom' }}
                  />
                )}
              </LineChart>
            </ResponsiveContainer>
            <figcaption className="muted" style={{ fontSize: '0.76rem', marginTop: 6 }}>
              Monte Carlo expected total cost by repair hour.
              {optimalPt && (
                <span> Optimal window: <strong>{optimalPt.repair_at_h}h</strong> (${optimalPt.expected_cost_usd.toLocaleString()}, P(fail) {formatPercent(optimalPt.failure_probability)}).</span>
              )}
              {chosenPt && (
                <span> Chosen repair: <strong>{chosenPt.repair_at_h}h</strong> (${chosenPt.expected_cost_usd.toLocaleString()}, P(fail) {formatPercent(chosenPt.failure_probability)}).</span>
              )}
            </figcaption>
          </figure>
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <ScenarioCompare
          runs={pinned}
          onRemove={(id) => setPinned((p) => p.filter((item) => item.id !== id))}
          onClear={() => setPinned([])}
        />
      </div>
    </main>
  );
}
