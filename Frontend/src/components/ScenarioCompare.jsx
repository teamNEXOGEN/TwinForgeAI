import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatHours, formatPercent } from '../utils/format.js';

const describe = (i) => `${i.load_delta_pct >= 0 ? '+' : ''}${i.load_delta_pct}% load, ${i.ambient_delta_c >= 0 ? '+' : ''}${i.ambient_delta_c} °C, delay ${i.delay_maintenance_days} d`;

/** Side-by-side comparison of pinned what-if runs (plus the baseline). */
export default function ScenarioCompare({ runs = [], onRemove, onClear }) {
  if (runs.length === 0) {
    return <div className="card"><h2>Scenario comparison</h2><div className="muted">Run a simulation and click “Pin to compare” to line up several futures side by side.</div></div>;
  }
  const base = runs[0].baseline;
  const rows = [{ id: 'baseline', label: 'Baseline (no change)', result: base }, ...runs.map((r, i) => ({ id: r.id, label: `#${i + 1}: ${describe(r.inputs)}`, result: r.result, recommendation: r.recommendation }))];
  const chart = rows.map((r, i) => ({ name: i === 0 ? 'Baseline' : `#${i}`, risk: r.result.risk }));
  return (
    <div className="card">
      <h2>
        <span>Scenario comparison</span>
        <button className="btn" onClick={onClear}>Clear all</button>
      </h2>
      <table style={{ width: '100%', borderCollapse: 'collapse' }} data-testid="compare-table">
        <thead>
          <tr className="muted" style={{ textAlign: 'left', fontSize: 12 }}><th>Scenario</th><th>RUL</th><th>Risk</th><th>Downtime</th><th>Cost</th><th>Action</th><th /></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} style={{ borderTop: '1px solid #263041' }} data-testid={`compare-row-${r.id}`}>
              <td style={{ padding: '6px 4px' }}>{r.label}</td>
              <td className="mono">{formatHours(r.result.rul_hours)}</td>
              <td className="mono">{formatPercent(r.result.risk)}</td>
              <td className="mono">{r.result.downtime_hours} h</td>
              <td className="mono">${r.result.cost_usd.toLocaleString()}</td>
              <td className="muted">{r.recommendation || '–'}</td>
              <td>{r.id !== 'baseline' && <button className="btn" aria-label={`Remove ${r.label}`} onClick={() => onRemove(r.id)}>✕</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ marginTop: 12 }}>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={chart} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
            <XAxis dataKey="name" stroke="#8a94a6" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
            <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
            <Bar dataKey="risk" fill="#f0a02b" isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
