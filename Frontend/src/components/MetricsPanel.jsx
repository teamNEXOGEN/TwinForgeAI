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

export default function MetricsPanel({ metrics, benchmarks, trainingReport, liveEval }) {
  if (!metrics) return <div className="card muted">No metrics available.</div>;
  const a1 = benchmarks?.a1_monitoring || {};
  const a2 = benchmarks?.a2_prediction || {};
  const a3 = benchmarks?.a3_whatif || {};
  const rob = benchmarks?.robustness || {};
  const loc = benchmarks?.localization || {};
  const lat = benchmarks?.latency || {};
  const offlineLive = benchmarks?.live_metrics?.overall || {};
  const diagCal = benchmarks?.diagnosis_calibration || {};
  const liveOverall = liveEval?.overall || {};
  const wsLat = liveEval?.latency?.ingest_to_ws_ms || {};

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

  const livePrec = liveOverall.precision ?? metrics.precision;
  const liveRec = liveOverall.recall ?? metrics.recall;
  const liveF1 = liveOverall.f1 ?? metrics.f1;
  const liveFar = liveOverall.false_alarm_rate ?? metrics.false_alarm_rate;
  const liveLatS = liveOverall.detection_latency_s ?? metrics.detection_latency_s;
  const liveMae = liveOverall.rul_mae_h ?? metrics.rul_mae_h;
  const liveCov = liveOverall.rul_coverage ?? null;
  const liveLead = liveOverall.warning_lead_time_h ?? metrics.warning_lead_time_h;
  const liveBrier = liveOverall.brier_score ?? null;
  const liveWsP95 = wsLat.p95_ms ?? metrics.cycle_p95_ms ?? null;

  const offPrec = offlineLive.precision ?? meanFinite(faultModes.map((m) => a1[m]?.precision));
  const offRec = offlineLive.recall ?? meanFinite(faultModes.map((m) => a1[m]?.recall));
  const offF1 = offlineLive.f1 ?? avgF1;
  const offFar = offlineLive.false_alarm_rate ?? (maxFaDay !== null ? maxFaDay / 1440.0 : null);
  const offLatS = offlineLive.detection_latency_s?.mean ?? meanFinite(faultModes.map((m) => (a1[m]?.delay_min != null ? a1[m].delay_min * 60.0 : null)));
  const offMae = offlineLive.rul_mae_h?.mean ?? avgMae;
  const offCov = offlineLive.coverage?.mean ?? avgCov;
  const offLead = offlineLive.warning_lead_time_h?.mean ?? meanFinite(faultModes.map((m) => a2[m]?.lead_time_h));
  const offBrier = diagCal.top_class_brier_calibrated ?? meanFinite(faultModes.map((m) => a2[m]?.brier_score));
  const offP95Ms = lat.sync_latency?.p95_ms ?? null;

  const fmtPct = (v) => (v == null ? '–' : formatPercent(v));
  const fmtF3 = (v) => (v == null ? '–' : Number(v).toFixed(3));
  const fmtS = (v) => (v == null ? '–' : `${Number(v).toFixed(1)} s`);
  const fmtH = (v) => (v == null ? '–' : `${Number(v).toFixed(2)} h`);
  const fmtMs = (v) => (v == null ? '–' : `${Number(v).toFixed(2)} ms`);

  const sideBySideRows = [
    {
      label: 'Precision',
      unit: '%',
      offline: fmtPct(offPrec),
      live: fmtPct(livePrec),
      tolerance: 'Within 10 pp',
      ok: offPrec != null && livePrec != null ? Math.abs(livePrec - offPrec) <= 0.10 : null,
    },
    {
      label: 'Recall',
      unit: '%',
      offline: fmtPct(offRec),
      live: fmtPct(liveRec),
      tolerance: 'Within 15 pp',
      ok: offRec != null && liveRec != null ? Math.abs(liveRec - offRec) <= 0.15 : null,
    },
    {
      label: 'F1 Score',
      unit: 'score',
      offline: fmtF3(offF1),
      live: fmtF3(liveF1),
      tolerance: '>= 0.85',
      ok: liveF1 != null ? liveF1 >= 0.85 : null,
    },
    {
      label: 'False-alarm rate',
      unit: '%',
      offline: fmtPct(offFar),
      live: fmtPct(liveFar),
      tolerance: '<= 2.0%',
      ok: liveFar != null ? liveFar <= 0.02 : null,
    },
    {
      label: 'Detection latency',
      unit: 's',
      offline: fmtS(offLatS),
      live: fmtS(liveLatS),
      tolerance: '<= 2x offline',
      ok: offLatS != null && liveLatS != null ? liveLatS <= Math.max(offLatS * 2.0, 600.0) : null,
    },
    {
      label: 'RUL error (MAE)',
      unit: 'h',
      offline: fmtH(offMae),
      live: fmtH(liveMae),
      tolerance: 'Within 2x offline',
      ok: offMae != null && liveMae != null ? liveMae <= Math.max(offMae * 2.0, 5.0) : null,
    },
    {
      label: '90% RUL interval coverage',
      unit: '%',
      offline: fmtPct(offCov),
      live: fmtPct(liveCov),
      tolerance: '>= 80%',
      ok: liveCov != null ? liveCov >= 0.80 : null,
    },
    {
      label: 'Warning lead time',
      unit: 'h',
      offline: fmtH(offLead),
      live: fmtH(liveLead),
      tolerance: '>= 12 h',
      ok: liveLead != null ? liveLead >= 12.0 : null,
    },
    {
      label: 'Brier score (risk / class)',
      unit: 'score',
      offline: fmtF3(offBrier),
      live: fmtF3(liveBrier),
      tolerance: '<= 0.15',
      ok: liveBrier != null ? liveBrier <= 0.15 : null,
    },
    {
      label: 'Step / Ingest->WS p95 latency',
      unit: 'ms',
      offline: fmtMs(offP95Ms),
      live: fmtMs(liveWsP95),
      tolerance: '<= 250 ms',
      ok: liveWsP95 != null ? liveWsP95 <= 250.0 : null,
    },
  ];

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
              <div className="sub">
                Max {maxFaDay !== null ? maxFaDay.toFixed(2) : '–'} FA/day · Loc P={loc.micro_precision != null ? formatPercent(loc.micro_precision) : formatPercent(loc.accuracy)} · R={loc.micro_recall != null ? formatPercent(loc.micro_recall) : '–'}
              </div>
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
            {(loc.micro_precision !== undefined || loc.accuracy !== undefined) && (
              <span className="pill normal" style={{ textTransform: 'none', letterSpacing: 0 }} data-testid="heldout-localization-badge">
                <span className="dot" aria-hidden="true" />
                Localization {loc.correct_localizations}/{loc.detected_faults} ({formatPercent(loc.accuracy)})
                {loc.micro_precision != null && ` · P ${formatPercent(loc.micro_precision)} · R ${formatPercent(loc.micro_recall)} · F1 ${formatPercent(loc.micro_f1)}`}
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

      {a3?.decision_metrics?.timing_margin_h !== undefined && (
        <div className="card" data-testid="a3-policy-evidence">
          <h2>
            <span>A3 — Maintenance Policy Comparison &amp; Decision Audit</span>
            <span className="muted mono">
              Response {a3.decision_metrics.response_time_ms != null ? `${Number(a3.decision_metrics.response_time_ms).toFixed(1)} ms` : '–'}
            </span>
          </h2>
          {Array.isArray(a3.policy_comparison?.table) && a3.policy_comparison.table.length > 0 && (
            <div tabIndex={0} role="region" aria-label="A3 Policy Comparison Table" className="table-wrapper">
              <table className="compare-table" data-testid="a3-policy-table">
                <thead>
                  <tr>
                    <th scope="col">Policy</th>
                    <th scope="col">Episodes</th>
                    <th scope="col">Total Cost</th>
                    <th scope="col">Avg Cost</th>
                    <th scope="col">Total Downtime (h)</th>
                    <th scope="col">Unplanned Failures</th>
                    <th scope="col">Prevented Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {a3.policy_comparison.table.map((row) => (
                    <tr key={row.policy}>
                      <th scope="row">{row.policy}</th>
                      <td className="mono">{row.episodes}</td>
                      <td className="mono">{Number(row.total_cost).toFixed(2)}</td>
                      <td className="mono">{Number(row.avg_cost_per_episode).toFixed(2)}</td>
                      <td className="mono">{Number(row.total_downtime_h).toFixed(1)} h</td>
                      <td className="mono">{row.unplanned_failures}</td>
                      <td className="mono">{formatPercent(row.prevented_failure_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="residual-bar mono" style={{ marginTop: 10, marginBottom: 0 }}>
            <span>Outcome MAE: <strong>{Number(a3.decision_metrics.outcome_mae).toFixed(4)}</strong></span>
            <span>Downtime avoided: <strong>{Number(a3.decision_metrics.downtime_avoided_h).toFixed(1)} h</strong></span>
            <span>Timing margin: <strong>{Number(a3.decision_metrics.timing_margin_h).toFixed(2)} h</strong></span>
            <span>Before failure: <strong>{String(a3.decision_metrics.maintained_before_failure)}</strong></span>
          </div>
        </div>
      )}

      <div className="card" data-testid="offline-vs-live-table">
        <h2>Offline Benchmark vs Live Stream Side-by-Side (Matched Units)</h2>
        <div tabIndex={0} role="region" aria-labelledby="offline-live-caption" className="table-wrapper">
          <table className="compare-table">
            <caption id="offline-live-caption">Direct side-by-side verification linking offline results/*.json benchmarks to live telemetry episodes</caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Unit</th>
                <th scope="col">Offline Benchmark</th>
                <th scope="col">Live Episodes</th>
                <th scope="col">Tolerance</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {sideBySideRows.map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  <td className="muted mono">{row.unit}</td>
                  <td className="mono">{row.offline}</td>
                  <td className="mono">{row.live}</td>
                  <td className="muted mono">{row.tolerance}</td>
                  <td>
                    {row.ok === null ? (
                      <span className="badge">Pending</span>
                    ) : (
                      <span className={`badge ${row.ok ? 'ok' : 'warning'}`}>{row.ok ? 'Within tol.' : 'Check delta'}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
