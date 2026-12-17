import { formatPercent } from '../utils/format.js';

const ROWS = [
  ['Precision', 'precision', formatPercent],
  ['Recall', 'recall', formatPercent],
  ['F1', 'f1', formatPercent],
  ['False-alarm rate', 'false_alarm_rate', formatPercent],
  ['Detection latency', 'detection_latency_s', (v) => `${v} s`],
  ['RUL error (MAE)', 'rul_mae_h', (v) => `${v} h`],
  ['Warning lead time', 'warning_lead_time_h', (v) => `${v} h`],
  ['API p95 latency', 'api_p95_ms', (v) => `${v} ms`],
];

export default function MetricsPanel({ metrics }) {
  if (!metrics) return <div className="card muted">No metrics available.</div>;
  return (
    <div className="card">
      <h2>Performance evidence</h2>
      <div className="kpis">
        {ROWS.map(([label, key, fmt]) => (
          <div className="kpi" key={key}><div className="label">{label}</div><div className="value">{metrics[key] === null || metrics[key] === undefined ? '–' : fmt(metrics[key])}</div></div>
        ))}
      </div>
      {metrics.note && <div className="muted" style={{ marginTop: 10 }}>{metrics.note}</div>}
    </div>
  );
}
