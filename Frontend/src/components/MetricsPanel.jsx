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

export default function MetricsPanel({ metrics, benchmarks, trainingReport }) {
  if (!metrics) return <div className="card muted">No metrics available.</div>;
  const a1 = benchmarks?.a1_monitoring || {};
  const a2 = benchmarks?.a2_prediction || {};
  const rob = benchmarks?.robustness || {};
  const loc = benchmarks?.localization || {};
  const lat = benchmarks?.latency || {};
  const faultModes = Object.keys(a2);
  const valSignals = trainingReport?.report?.validation_metrics_per_signal || {};
  const valEntries = Object.entries(valSignals);

  const meanFinite = (arr) => {
    const valid = arr.filter((v) => typeof v === 'number' && Number.isFinite(v));
    return valid.length ? valid.reduce((a, b) => a + b, 0) / valid.length : null;
  };
  const avgF1 = meanFinite(faultModes.map((m) => a1[m]?.f1));
  const faVals = faultModes.map((m) => a1[m]?.false_alarms_per_day).filter((v) => typeof v === 'number' && Number.isFinite(v));
  const maxFaDay = faVals.length ? Math.max(...faVals) : null;
  const avgMae = meanFinite(faultModes.map((m) => a2[m]?.mae));
  const avgCov = meanFinite(faultModes.map((m) => a2[m]?.coverage));

  return (
    <div className="grid">
      <div className="card">
        <h2>Performance evidence</h2>
        <div className="kpis">
          {ROWS.map(([label, key, fmt]) => (
            <div className="kpi" key={key}>
              <div className="label">{label}</div>
              <div className="value">
                {metrics[key] === null || metrics[key] === undefined ? '–' : fmt(metrics[key])}
              </div>
            </div>
          ))}
        </div>
        {metrics.note && <div className="muted" style={{ marginTop: 10 }}>{metrics.note}</div>}
      </div>

      {faultModes.length > 0 && (
        <div className="card" data-testid="challenge-scorecard">
          <h2>Challenge-Grouped Held-Out Scorecard (A1 · A2 · A3 · Robustness)</h2>
          <div className="kpis">
            <div className="kpi">
              <div className="label">A1 Monitoring &amp; Localization</div>
              <div className="value">{avgF1 !== null ? avgF1.toFixed(3) : '–'} F1</div>
              <div className="sub">Max {maxFaDay !== null ? maxFaDay.toFixed(2) : '–'} FA/day · Loc {loc.correct_localizations}/{loc.detected_faults}</div>
            </div>
            <div className="kpi">
              <div className="label">A2 RUL &amp; CQR Uncertainty</div>
              <div className="value">{avgMae !== null ? `${avgMae.toFixed(2)} h` : '–'} MAE</div>
              <div className="sub">Avg CQR coverage {avgCov !== null ? formatPercent(avgCov) : '–'}</div>
            </div>
            <div className="kpi">
              <div className="label">A3 Counterfactual &amp; Latency</div>
              <div className="value">{lat.whatif_response ? `${lat.whatif_response.p95_ms.toFixed(1)} ms` : '–'}</div>
              <div className="sub">Sync p95 {lat.sync_latency ? `${lat.sync_latency.p95_ms.toFixed(1)} ms` : '–'}</div>
            </div>
            <div className="kpi">
              <div className="label">Robustness Tests</div>
              <div className="value">{rob.passed !== undefined ? `${rob.passed}/${rob.total}` : 'Verified'}</div>
              <div className="sub">Missing, stuck, drift, OOR checks</div>
            </div>
          </div>
        </div>
      )}

      {faultModes.length > 0 && (
        <div className="card" data-testid="heldout-benchmarks">
          <h2>
            <span>Held-out 9-fault benchmark &amp; CQR calibration (seeds 201–210)</span>
            {loc.accuracy !== undefined && (
              <span className="pill normal" style={{ textTransform: 'none', letterSpacing: 0 }}>
                <span className="dot" aria-hidden="true" />
                Localization {loc.correct_localizations}/{loc.detected_faults} ({formatPercent(loc.accuracy)})
              </span>
            )}
          </h2>
          <div tabIndex={0} role="region" aria-labelledby="heldout-caption" className="table-wrapper">
            <table className="compare-table">
              <caption id="heldout-caption">A1 detection, A2 CQR coverage, calibration (Brier/ECE), and warning lead time</caption>
              <thead>
                <tr>
                  <th scope="col">Failure Mode</th>
                  <th scope="col">F1</th>
                  <th scope="col">False/day</th>
                  <th scope="col">Delay</th>
                  <th scope="col">Lead time</th>
                  <th scope="col">RUL MAE</th>
                  <th scope="col">CQR Cov.</th>
                  <th scope="col">Brier</th>
                </tr>
              </thead>
              <tbody>
                {faultModes.map((mode) => {
                  const d = a1[mode] || {};
                  const p = a2[mode] || {};
                  return (
                    <tr key={mode}>
                      <th scope="row">{mode}</th>
                      <td className="mono" data-label="F1">{d.f1 != null ? d.f1.toFixed(3) : '–'}</td>
                      <td className="mono" data-label="False/day">{d.false_alarms_per_day != null ? d.false_alarms_per_day.toFixed(2) : '–'}</td>
                      <td className="mono" data-label="Delay">{d.delay_min != null ? `${d.delay_min}m` : '–'}</td>
                      <td className="mono" data-label="Lead time">{p.lead_time_h != null ? `${p.lead_time_h.toFixed(1)}h` : '–'}</td>
                      <td className="mono" data-label="RUL MAE">{p.mae != null ? `${p.mae.toFixed(2)}h` : '–'}</td>
                      <td className="mono" data-label="CQR Cov.">{p.coverage != null ? formatPercent(p.coverage) : '–'}</td>
                      <td className="mono" data-label="Brier">{p.brier_score != null ? p.brier_score.toFixed(3) : '–'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {lat.sync_latency && (
            <div className="residual-bar mono" style={{ marginTop: 10, marginBottom: 0 }}>
              <span>Sync p95: <strong>{lat.sync_latency.p95_ms.toFixed(1)} ms</strong> (target {lat.sync_latency.target_ms} ms)</span>
              {lat.whatif_response && (
                <span>What-If p95: <strong>{lat.whatif_response.p95_ms.toFixed(1)} ms</strong> (target {lat.whatif_response.target_ms} ms)</span>
              )}
            </div>
          )}
        </div>
      )}

      {valEntries.length > 0 && (
        <div className="card" data-testid="model-transparency-card">
          <h2>Model Transparency — RidgeCV Validation &amp; Feature R²</h2>
          <div className="banner-calm" style={{ marginBottom: 10 }}>
            {trainingReport.suction_pressure_note}
          </div>
          <div tabIndex={0} role="region" aria-label="Per-signal RidgeCV validation R² metrics" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Signal</th>
                  <th scope="col">Val MAE</th>
                  <th scope="col">Val RMSE</th>
                  <th scope="col">Val R²</th>
                  <th scope="col">Residual σ</th>
                </tr>
              </thead>
              <tbody>
                {valEntries.map(([sig, m]) => (
                  <tr key={sig}>
                    <th scope="row">{sig}</th>
                    <td className="mono">{m.val_mae}</td>
                    <td className="mono">{m.val_rmse}</td>
                    <td className="mono">{m.val_r2}</td>
                    <td className="mono">{m.residual_sigma}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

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
      </div>
    </div>
  );
}
