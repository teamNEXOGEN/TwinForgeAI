import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatHours, formatPercent } from '../utils/format.js';

const describe = (i) => {
  const base = `${i.load_delta_pct >= 0 ? '+' : ''}${i.load_delta_pct}% load, ${i.ambient_delta_c >= 0 ? '+' : ''}${i.ambient_delta_c} °C, delay ${i.delay_maintenance_days} d`;
  return i.repair_at_h !== null && i.repair_at_h !== undefined ? `${base}, repair @ ${i.repair_at_h}h` : base;
};

/** Side-by-side comparison of pinned what-if runs (plus the baseline). */
export default function ScenarioCompare({ runs = [], onRemove, onClear }) {
  if (runs.length === 0) {
    return (
      <div className="card">
        <h2>Scenario comparison</h2>
        <div className="muted">Run a simulation and click “Pin to compare” to line up several futures side by side.</div>
      </div>
    );
  }
  const base = runs[0].baseline;
  const rows = [
    { id: 'baseline', label: 'Baseline (no change)', result: base, deltaDt: 0, deltaCost: 0 },
    ...runs.slice(0, 4).map((r, i) => ({
      id: r.id,
      label: `#${i + 1}: ${describe(r.inputs)}`,
      result: r.result,
      deltaDt: Number((r.result.downtime_hours - base.downtime_hours).toFixed(1)),
      deltaCost: r.result.cost_usd - base.cost_usd,
      recommendation: r.recommendation,
      actByHours: r.act_by_hours ?? null,
    })),
  ];
  const chart = rows.map((r, i) => ({ name: i === 0 ? 'Baseline' : `#${i}`, risk: r.result.risk }));

  return (
    <div className="card">
      <h2>
        <span>Scenario comparison ({Math.min(runs.length, 4)}/4 pinned)</span>
        <button type="button" className="btn" onClick={onClear}>Clear all</button>
      </h2>
      <div tabIndex={0} role="region" aria-labelledby="compare-caption" className="table-wrapper">
        <table className="compare-table" data-testid="compare-table">
          <caption id="compare-caption">Pump what-if simulation comparison (up to 4 scenarios) against current baseline</caption>
          <thead>
            <tr>
              <th scope="col">Scenario</th>
              <th scope="col">RUL</th>
              <th scope="col">Risk</th>
              <th scope="col">Downtime (Δ)</th>
              <th scope="col">Cost (Δ)</th>
              <th scope="col">Action</th>
              <th scope="col"><span className="muted">Remove</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} data-testid={`compare-row-${r.id}`}>
                <th scope="row">{r.label}</th>
                <td className="mono" data-label="RUL">{formatHours(r.result.rul_hours)}</td>
                <td className="mono" data-label="Risk">{formatPercent(r.result.risk)}</td>
                <td className="mono" data-label="Downtime">
                  {r.result.downtime_hours} h
                  {r.id !== 'baseline' && (
                    <span className="muted"> ({r.deltaDt >= 0 ? `+${r.deltaDt}` : r.deltaDt}h)</span>
                  )}
                </td>
                <td className="mono" data-label="Cost">
                  ${r.result.cost_usd.toLocaleString()}
                  {r.id !== 'baseline' && (
                    <span className="muted"> ({r.deltaCost >= 0 ? `+$${r.deltaCost.toLocaleString()}` : `-$${Math.abs(r.deltaCost).toLocaleString()}`})</span>
                  )}
                </td>
                <td className="muted" data-label="Action">
                  <span>{r.recommendation || '–'}</span>
                  {r.actByHours !== null && r.actByHours !== undefined && (
                    <span className="badge warning mono" style={{ marginLeft: 6 }}>
                      {r.actByHours <= 0 ? '0h' : `${Number.isInteger(Number(r.actByHours)) ? Number(r.actByHours) : Number(r.actByHours).toFixed(1)}h`}
                    </span>
                  )}
                </td>
                <td>
                  {r.id !== 'baseline' && (
                    <button type="button" className="btn" aria-label={`Remove ${r.label}`} onClick={() => onRemove(r.id)}>
                      ✕
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div style={{ marginTop: 12 }}>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={chart} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
            <XAxis dataKey="name" stroke="#8a94a6" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
            <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
            <Bar dataKey="risk" name="Failure risk" fill="#f0a02b" isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
