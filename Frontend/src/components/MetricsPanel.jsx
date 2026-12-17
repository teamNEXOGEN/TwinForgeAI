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

const PUMP_COVERAGE = [
  ['Normal Operation', 'Healthy baseline across daily demand curve', '0 false alarms'],
  ['High Load Normal (A1)', 'Heavy pump demand (92% load) within affinity curve', 'Distinguished from fault'],
  ['Bearing Wear (A2)', 'Vibration & bearing temperature drift upward', 'Localized to bearings'],
  ['Cavitation (A2)', 'Suction pressure drop + noisy vibration & flow loss', 'Localized to impeller'],
  ['Overheating (A2)', 'Winding/bearing temperature & motor current surge', 'Localized to motor'],
  ['Seal Leakage (A2)', 'Discharge pressure sag & volumetric flow drop', 'Localized to mechanical seal'],
  ['Sensor Stuck', 'Flat-lined vibration channel during varying load', 'Isolated sensor fault'],
];

export default function MetricsPanel({ metrics }) {
  if (!metrics) return <div className="card muted">No metrics available.</div>;
  return (
<<<<<<< HEAD
    <div className="card">
      <h2>Performance evidence</h2>
      <div className="kpis">
        {ROWS.map(([label, key, fmt]) => (
          <div className="kpi" key={key}><div className="label">{label}</div><div className="value">{metrics[key] === null || metrics[key] === undefined ? '–' : fmt(metrics[key])}</div></div>
        ))}
=======
    <div className="grid">
      <div className="card">
        <h2>Performance evidence</h2>
        <div className="kpis">
          {ROWS.map(([label, key, fmt]) => (
            <div className="kpi" key={key}>
              <div className="label">{label}</div>
              <div className="value">{fmt(metrics[key])}</div>
            </div>
          ))}
        </div>
        {metrics.note && <div className="muted" style={{ marginTop: 10 }}>{metrics.note}</div>}
      </div>

      <div className="card">
        <h2>Centrifugal Pump Scenario Verification Matrix</h2>
        <div tabIndex={0} role="region" aria-labelledby="bench-caption" className="table-wrapper">
          <table className="compare-table">
            <caption id="bench-caption">Coverage across normal, stress, degradation, and sensor disruption regimes</caption>
            <thead>
              <tr>
                <th scope="col">Scenario</th>
                <th scope="col">Physical Signature</th>
                <th scope="col">Expected Behavior</th>
              </tr>
            </thead>
            <tbody>
              {PUMP_COVERAGE.map(([scen, sig, exp]) => (
                <tr key={scen}>
                  <th scope="row">{scen}</th>
                  <td className="muted" data-label="Signature">{sig}</td>
                  <td data-label="Expected">{exp}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
>>>>>>> 3ae50aa2ca2d1b393b73b451599babee5f3d3bde
      </div>
    </div>
  );
}
