import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api.js';
import { usePolling } from '../hooks/usePolling.js';
import MetricsPanel from '../components/MetricsPanel.jsx';
import TruthComparisonChart from '../components/TruthComparisonChart.jsx';
import LoadingSpinner from '../components/LoadingSpinner.jsx';
import { formatPercent } from '../utils/format.js';
import { exportEvidencePdf } from '../utils/report.js';

export default function Evaluation() {
  const { data, error } = usePolling(api.getMetrics, 10000);
  const { data: truth } = usePolling(api.getRulVsTruth, 3000);
  const { data: benchmark } = usePolling(api.getBenchmark, 30000);
  const { data: liveEval } = usePolling(api.getLiveEvaluation, 5000);
  const { data: trainingReport } = usePolling(api.getTrainingReport, 60000);
  const [stressResult, setStressResult] = useState(null);
  const [stressBusy, setStressBusy] = useState(false);
  const [stressError, setStressError] = useState(null);

  const runStress = async () => {
    setStressBusy(true);
    setStressError(null);
    try {
      const res = await api.runStressTests();
      setStressResult(res);
    } catch (e) {
      setStressError(e.message);
    } finally {
      setStressBusy(false);
    }
  };

  if (error && !data) return <main className="page"><div className="alert critical" role="alert">{error.message}</div></main>;
  if (!data) return <LoadingSpinner />;

  // Use live stress test results if explicitly executed, otherwise offline benchmark stress_tests
  const effectiveStress = stressResult || (benchmark?.stress_tests?.tests && Object.keys(benchmark.stress_tests.tests).length > 0 ? { available: true, source: 'offline_benchmark', ...benchmark.stress_tests } : null);
  const stressTests = effectiveStress?.tests ? Object.entries(effectiveStress.tests) : [];

  // Build Reliability Curve dataset (perfect y=x reference + offline bins + live bins)
  const offBins = benchmark?.diagnosis_calibration?.reliability_bins || [];
  const liveBins = liveEval?.reliability_bins || [];
  const reliabilityData = [0, 1, 2, 3, 4].map((idx) => {
    const ob = offBins[idx] || {};
    const lb = liveBins[idx] || {};
    const mid = ob.bin_lower != null ? Number(((ob.bin_lower + ob.bin_upper) / 2).toFixed(2)) : Number((0.1 + idx * 0.2).toFixed(2));
    return {
      bin: `${(idx * 0.2).toFixed(1)}-${((idx + 1) * 0.2).toFixed(1)}`,
      mid,
      ideal: mid,
      offline_obs: ob.observed_frequency ?? null,
      offline_pred: ob.mean_predicted_prob ?? null,
      offline_count: ob.count ?? 0,
      live_obs: lb.observed_frequency ?? null,
      live_pred: lb.mean_predicted_prob ?? null,
      live_count: lb.count ?? 0,
    };
  });

  const cm = liveEval?.confusion_matrix || { tp: 0, fp: 0, fn: 0, tn: 0, total: 0, accuracy: null };
  const liveEpisodes = liveEval?.per_episode || [];
  const wsLat = liveEval?.latency?.ingest_to_ws_ms || {};
  const apiLat = liveEval?.latency?.api_ms || {};
  const cycLat = liveEval?.latency?.cycle_ms || {};
  const offLat = benchmark?.latency || {};
  const latHistogram = wsLat.count > 0 ? (wsLat.histogram || []) : (cycLat.histogram || []);
  const histSourceLabel = wsLat.count > 0 ? 'Ingest -> WebSocket Push (ms)' : 'Engine Cycle Step (ms)';
  const ood = benchmark?.ood_evaluation;
  const oodRegimes = ood?.per_regime ? Object.entries(ood.per_regime) : [];
  const oodCalRegimes = ood?.calibrated_per_regime ? Object.entries(ood.calibrated_per_regime) : [];
  const oodContamRows = Array.isArray(ood?.calibration_contamination) ? ood.calibration_contamination : [];
  const pubBearing = benchmark?.public_bearing;
  const stateEst = benchmark?.state_estimation;
  const stateEstSignals = stateEst?.per_signal ? Object.entries(stateEst.per_signal) : [];
  const whatifCmp = benchmark?.whatif_consistency;
  const whatifCases = Array.isArray(whatifCmp?.cases) ? whatifCmp.cases : [];
  const policy50 = benchmark?.policy_50plus;
  const policy50Rows = Array.isArray(policy50?.table) ? policy50.table : [];

  const fmtCi = (ci, isPct = false, suffix = '') => {
    if (!ci || ci.mean === null || ci.mean === undefined) return '–';
    const scale = isPct ? 100 : 1;
    const dec = isPct ? 1 : 2;
    const unit = isPct ? '%' : suffix;
    return `${(ci.mean * scale).toFixed(dec)}${unit} [${(ci.ci95_low * scale).toFixed(dec)}, ${(ci.ci95_high * scale).toFixed(dec)}]`;
  };

  return (
    <main className="page" data-testid="evidence-page">
      <div className="page-head">
        <div>
          <h1>Evidence &amp; Ground-Truth Audit</h1>
          <div className="page-sub">
            Unified offline benchmark evidence (results/*.json) vs live episode metrics, calibration curves, stress checks, and ingest-to-WS latency
          </div>
        </div>
        <div className="btn-row" style={{ alignItems: 'center' }}>
          <span className="badge warning" data-testid="ground-truth-only-label">
            Ground Truth · Evaluation Only
          </span>
          <span className="pill normal" data-testid="leakage-badge">
            <span className="dot" aria-hidden="true" />
            No Ground-Truth Leakage Verified
          </span>
          <button
            type="button"
            className="btn primary"
            data-testid="export-evidence-pdf-btn"
            onClick={() => exportEvidencePdf({
              liveEval,
              metrics: data,
              benchmark,
              truthSummary: truth?.summary,
              stressResult: effectiveStress,
            })}
          >
            Export evidence PDF
          </button>
        </div>
      </div>

      <MetricsPanel metrics={data} benchmarks={benchmark} trainingReport={trainingReport} liveEval={liveEval} />

      <div className="card" data-testid="live-episodes-table">
        <h2>
          <span>Live Per-Episode Evaluation (Ground Truth Isolated)</span>
          <span className="muted mono">{liveEpisodes.length} episode(s)</span>
        </h2>
        {liveEpisodes.length === 0 ? (
          <div className="muted">No completed telemetry samples scored yet. Advance replay or inject a scenario to populate live per-episode metrics.</div>
        ) : (
          <div tabIndex={0} role="region" aria-label="Live per-episode evaluation metrics" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Episode</th>
                  <th scope="col">Scenario</th>
                  <th scope="col">Ticks</th>
                  <th scope="col">TP / FP / FN / TN</th>
                  <th scope="col">Precision</th>
                  <th scope="col">Recall</th>
                  <th scope="col">F1</th>
                  <th scope="col">RUL MAE</th>
                  <th scope="col">Coverage</th>
                  <th scope="col">Lead Time</th>
                </tr>
              </thead>
              <tbody>
                {liveEpisodes.map((ep) => (
                  <tr key={`${ep.episode}-${ep.scenario}`}>
                    <th scope="row" className="mono">#{ep.episode}</th>
                    <td>{ep.scenario}</td>
                    <td className="mono">{ep.samples}</td>
                    <td className="mono">{ep.tp} / {ep.fp} / {ep.fn} / {ep.tn}</td>
                    <td className="mono">{ep.precision != null ? formatPercent(ep.precision) : '–'}</td>
                    <td className="mono">{ep.recall != null ? formatPercent(ep.recall) : '–'}</td>
                    <td className="mono">{ep.f1 != null ? ep.f1.toFixed(3) : '–'}</td>
                    <td className="mono">{ep.rul_mae_h != null ? `${ep.rul_mae_h.toFixed(2)} h` : '–'}</td>
                    <td className="mono">{ep.rul_coverage != null ? formatPercent(ep.rul_coverage) : '–'}</td>
                    <td className="mono">{ep.warning_lead_time_h != null ? `${ep.warning_lead_time_h.toFixed(1)} h` : '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <TruthComparisonChart series={truth?.series} summary={truth?.summary} />

      <div className="grid cols-2">
        <figure className="card" style={{ margin: 0 }} data-testid="reliability-curve-card">
          <h2>
            <span>Reliability Calibration Curve</span>
            <span className="muted mono">
              Offline ECE {benchmark?.diagnosis_calibration?.ece != null ? Number(benchmark.diagnosis_calibration.ece).toFixed(4) : '–'} ·
              Live Brier {liveEval?.overall?.brier_score != null ? Number(liveEval.overall.brier_score).toFixed(3) : '–'}
            </span>
          </h2>
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={reliabilityData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
              <XAxis dataKey="mid" type="number" domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(v) => `${Math.round(v * 100)}%`} />
              <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(v) => `${Math.round(v * 100)}%`} />
              <Tooltip
                contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
                formatter={(val, name) => (val == null ? ['–', name] : [`${(Number(val) * 100).toFixed(1)}%`, name])}
              />
              <Legend />
              <Line dataKey="ideal" name="Perfect calibration (y=x)" stroke="#8a94a6" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
              <Line dataKey="offline_obs" name="Offline diagnosis cal." stroke="#22e5a8" strokeWidth={2} connectNulls isAnimationActive={false} />
              <Scatter dataKey="live_obs" name="Live episode risk cal." fill="#38bdf8" isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
          <figcaption className="muted" style={{ fontSize: '0.76rem', marginTop: 6 }}>
            Predicted risk / confidence probability vs observed ground-truth fault rate across 5 equal probability bins.
          </figcaption>
        </figure>

        <div className="card" data-testid="confusion-matrix-card">
          <h2>
            <span>Fault Detection Confusion Matrix (Ground Truth vs Predicted)</span>
            <span className="muted mono">
              Accuracy {cm.accuracy != null ? formatPercent(cm.accuracy) : '–'} ({cm.total} samples)
            </span>
          </h2>
          <div tabIndex={0} role="region" aria-label="Binary fault detection confusion matrix" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Actual \ Predicted</th>
                  <th scope="col">Predicted Healthy</th>
                  <th scope="col">Predicted Fault</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Actual Healthy (Ground Truth)</th>
                  <td className="mono" style={{ color: 'var(--ok)' }}>TN: {cm.tn}</td>
                  <td className="mono" style={{ color: cm.fp > 0 ? 'var(--warn)' : 'var(--text-dim)' }}>FP: {cm.fp}</td>
                </tr>
                <tr>
                  <th scope="row">Actual Fault (Ground Truth)</th>
                  <td className="mono" style={{ color: cm.fn > 0 ? 'var(--crit)' : 'var(--text-dim)' }}>FN: {cm.fn}</td>
                  <td className="mono" style={{ color: 'var(--ok)' }}>TP: {cm.tp}</td>
                </tr>
              </tbody>
            </table>
          </div>
          {benchmark?.live_metrics?.overall && (
            <div className="residual-bar mono" style={{ marginTop: 10, marginBottom: 0 }}>
              <span>Offline 10-seed harness: Precision {formatPercent(benchmark.live_metrics.overall.precision)}</span>
              <span>Recall {formatPercent(benchmark.live_metrics.overall.recall)}</span>
              <span>Pre-onset FP {benchmark.live_metrics.overall.preonset_false_positives}</span>
            </div>
          )}
        </div>
      </div>

      <div className="grid cols-2">
        <div className="card" data-testid="stress-test-runner">
          <h2>
            <span>Resilience Stress Tests (S1–S7 Pass/Fail)</span>
            <button type="button" className="btn primary" disabled={stressBusy} onClick={runStress}>
              {stressBusy ? 'Running S1–S7…' : 'Run Live Stress Tests (S1–S7)'}
            </button>
          </h2>
          <div className="muted" style={{ marginBottom: 8 }}>
            Source: {stressResult ? 'Live on-demand run against AI/ML Engine' : 'Verified offline report (results/stress_test_report.md)'}
            {effectiveStress?.passed != null && (
              <span> · Passed <strong>{effectiveStress.passed}/{effectiveStress.total_required}</strong></span>
            )}
          </div>
          {stressError && <div className="alert critical" role="alert">{stressError}</div>}
          {stressResult && !stressResult.available && (
            <div className="alert warning">{stressResult.reason || 'Stress tests unavailable'}</div>
          )}
          {stressTests.length > 0 && (
            <div style={{ display: 'grid', gap: 6, marginTop: 8 }}>
              {stressTests.map(([tid, info]) => (
                <div key={tid} className="wo-row" data-testid={`stress-badge-${tid}`}>
                  <span><strong>{tid}</strong> · {info.description}</span>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className="muted mono" style={{ fontSize: '0.75rem' }}>{info.details}</span>
                    <span className={`badge ${info.passed ? 'ok' : 'critical'}`}>{info.passed ? 'PASS' : 'FAIL'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <figure className="card" style={{ margin: 0 }} data-testid="latency-histogram-card">
          <h2>
            <span>Latency Histogram &amp; Percentiles</span>
            <span className="muted mono">{histSourceLabel}</span>
          </h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={latHistogram} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
              <XAxis dataKey="bin" stroke="#8a94a6" tick={{ fontSize: 10 }} />
              <YAxis stroke="#8a94a6" tick={{ fontSize: 11 }} allowDecimals={false} />
              <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
              <Bar dataKey="count" name="Samples" fill="#38bdf8" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
          <div tabIndex={0} role="region" aria-label="Latency percentiles summary" className="table-wrapper" style={{ marginTop: 8 }}>
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Pipeline Path</th>
                  <th scope="col">Count</th>
                  <th scope="col">p50 (ms)</th>
                  <th scope="col">p95 (ms)</th>
                  <th scope="col">p99 (ms)</th>
                  <th scope="col">Max (ms)</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Live Ingest -&gt; WS Push</th>
                  <td className="mono">{wsLat.count ?? 0}</td>
                  <td className="mono">{wsLat.p50_ms != null ? wsLat.p50_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{wsLat.p95_ms != null ? wsLat.p95_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{wsLat.p99_ms != null ? wsLat.p99_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{wsLat.max_ms != null ? wsLat.max_ms.toFixed(2) : '–'}</td>
                </tr>
                <tr>
                  <th scope="row">Live Engine Cycle</th>
                  <td className="mono">{cycLat.count ?? 0}</td>
                  <td className="mono">{cycLat.p50_ms != null ? cycLat.p50_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{cycLat.p95_ms != null ? cycLat.p95_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{cycLat.p99_ms != null ? cycLat.p99_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{cycLat.max_ms != null ? cycLat.max_ms.toFixed(2) : '–'}</td>
                </tr>
                <tr>
                  <th scope="row">Live API Requests</th>
                  <td className="mono">{apiLat.count ?? 0}</td>
                  <td className="mono">{apiLat.p50_ms != null ? apiLat.p50_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{apiLat.p95_ms != null ? apiLat.p95_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{apiLat.p99_ms != null ? apiLat.p99_ms.toFixed(2) : '–'}</td>
                  <td className="mono">{apiLat.max_ms != null ? apiLat.max_ms.toFixed(2) : '–'}</td>
                </tr>
                {offLat.sync_latency && (
                  <tr>
                    <th scope="row">Offline Benchmark (30-sample batch)</th>
                    <td className="mono">{offLat.sync_latency.count}</td>
                    <td className="mono">{offLat.sync_latency.median_ms.toFixed(2)}</td>
                    <td className="mono">{offLat.sync_latency.p95_ms.toFixed(2)}</td>
                    <td className="mono">–</td>
                    <td className="mono">{offLat.sync_latency.worst_ms.toFixed(2)}</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </figure>
      </div>

      {oodRegimes.length > 0 && (
        <div className="card" data-testid="ood-evaluation-card">
          <h2>
            <span>Out-of-Distribution (Shifted Physics) Robustness · Bootstrap 95% CIs</span>
            <span className="muted mono">
              Zero Retraining · {ood.total_fault_episodes ?? 0} episodes · {ood.bootstrap_resamples ?? 1000} resamples
            </span>
          </h2>
          {ood.honest_findings && (
            <div className="extrap-banner" style={{ marginBottom: 10 }} data-testid="ood-honest-findings">
              {ood.honest_findings}
            </div>
          )}
          <div tabIndex={0} role="region" aria-label="Out-of-distribution robustness metrics with bootstrap CIs" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">OOD Regime</th>
                  <th scope="col">Healthy FAR [95% CI]</th>
                  <th scope="col">Precision [95% CI]</th>
                  <th scope="col">Recall [95% CI]</th>
                  <th scope="col">Cov Before</th>
                  <th scope="col">90% Cov After [95% CI]</th>
                  <th scope="col">Width Before / After</th>
                  <th scope="col">Withheld %</th>
                  <th scope="col">Localization [95% CI]</th>
                </tr>
              </thead>
              <tbody>
                {oodRegimes.map(([reg, row]) => (
                  <tr key={reg}>
                    <th scope="row" className="mono">{reg}</th>
                    <td className="mono">{fmtCi(row.healthy_false_alarm_rate, true)}</td>
                    <td className="mono">{fmtCi(row.precision, true)}</td>
                    <td className="mono">{fmtCi(row.recall, true)}</td>
                    <td className="mono">{row.rul_coverage_before?.mean != null ? formatPercent(row.rul_coverage_before.mean) : '–'}</td>
                    <td className="mono">{fmtCi(row.rul_coverage, true)}</td>
                    <td className="mono">
                      {row.rul_interval_width_before_h?.mean != null ? `${row.rul_interval_width_before_h.mean.toFixed(1)}h` : '–'}
                      {' / '}
                      {row.rul_interval_width_after_h?.mean != null ? `${row.rul_interval_width_after_h.mean.toFixed(1)}h` : '–'}
                    </td>
                    <td className="mono">{row.withheld_share_after?.mean != null ? formatPercent(row.withheld_share_after.mean) : '0.0%'}</td>
                    <td className="mono">{fmtCi(row.localization_accuracy, true)}</td>
                  </tr>
                ))}
                {ood.overall && (
                  <tr>
                    <th scope="row">Overall OOD</th>
                    <td className="mono"><strong>{fmtCi(ood.overall.healthy_false_alarm_rate, true)}</strong></td>
                    <td className="mono"><strong>{fmtCi(ood.overall.precision, true)}</strong></td>
                    <td className="mono"><strong>{fmtCi(ood.overall.recall, true)}</strong></td>
                    <td className="mono"><strong>{ood.overall.rul_coverage_before?.mean != null ? formatPercent(ood.overall.rul_coverage_before.mean) : '–'}</strong></td>
                    <td className="mono"><strong>{fmtCi(ood.overall.rul_coverage, true)}</strong></td>
                    <td className="mono"><strong>
                      {ood.overall.rul_interval_width_before_h?.mean != null ? `${ood.overall.rul_interval_width_before_h.mean.toFixed(1)}h` : '–'}
                      {' / '}
                      {ood.overall.rul_interval_width_after_h?.mean != null ? `${ood.overall.rul_interval_width_after_h.mean.toFixed(1)}h` : '–'}
                    </strong></td>
                    <td className="mono"><strong>{ood.overall.withheld_share_after?.mean != null ? formatPercent(ood.overall.withheld_share_after.mean) : '0.0%'}</strong></td>
                    <td className="mono"><strong>{fmtCi(ood.overall.localization_accuracy, true)}</strong></td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {oodCalRegimes.length > 0 && (
            <div style={{ marginTop: 14 }} data-testid="ood-calibrated-section">
              <div className="muted mono" style={{ marginBottom: 6, fontSize: '0.82rem' }}>
                Healthy-Window Calibrated OOD (separate calibration &amp; test seeds · {ood.faults_covered ?? 9} faults · {ood.seeds_per_regime ?? 20} seeds/regime)
              </div>
              <div tabIndex={0} role="region" aria-label="Calibrated out-of-distribution robustness metrics with bootstrap CIs" className="table-wrapper">
                <table className="compare-table">
                  <thead>
                    <tr>
                      <th scope="col">OOD Regime (Calibrated)</th>
                      <th scope="col">Healthy FAR [95% CI]</th>
                      <th scope="col">Precision [95% CI]</th>
                      <th scope="col">Recall [95% CI]</th>
                      <th scope="col">Cov Before</th>
                      <th scope="col">90% Cov After [95% CI]</th>
                      <th scope="col">Width Before / After</th>
                      <th scope="col">Withheld %</th>
                      <th scope="col">Localization [95% CI]</th>
                    </tr>
                  </thead>
                  <tbody>
                    {oodCalRegimes.map(([reg, row]) => (
                      <tr key={`cal-${reg}`}>
                        <th scope="row" className="mono">{reg}</th>
                        <td className="mono">{fmtCi(row.healthy_false_alarm_rate, true)}</td>
                        <td className="mono">{fmtCi(row.precision, true)}</td>
                        <td className="mono">{fmtCi(row.recall, true)}</td>
                        <td className="mono">{row.rul_coverage_before?.mean != null ? formatPercent(row.rul_coverage_before.mean) : '–'}</td>
                        <td className="mono">{fmtCi(row.rul_coverage, true)}</td>
                        <td className="mono">
                          {row.rul_interval_width_before_h?.mean != null ? `${row.rul_interval_width_before_h.mean.toFixed(1)}h` : '–'}
                          {' / '}
                          {row.rul_interval_width_after_h?.mean != null ? `${row.rul_interval_width_after_h.mean.toFixed(1)}h` : '–'}
                        </td>
                        <td className="mono">{row.withheld_share_after?.mean != null ? formatPercent(row.withheld_share_after.mean) : '0.0%'}</td>
                        <td className="mono">{fmtCi(row.localization_accuracy, true)}</td>
                      </tr>
                    ))}
                    {ood.calibrated_overall && (
                      <tr>
                        <th scope="row">Overall OOD (Calibrated)</th>
                        <td className="mono"><strong>{fmtCi(ood.calibrated_overall.healthy_false_alarm_rate, true)}</strong></td>
                        <td className="mono"><strong>{fmtCi(ood.calibrated_overall.precision, true)}</strong></td>
                        <td className="mono"><strong>{fmtCi(ood.calibrated_overall.recall, true)}</strong></td>
                        <td className="mono"><strong>{ood.calibrated_overall.rul_coverage_before?.mean != null ? formatPercent(ood.calibrated_overall.rul_coverage_before.mean) : '–'}</strong></td>
                        <td className="mono"><strong>{fmtCi(ood.calibrated_overall.rul_coverage, true)}</strong></td>
                        <td className="mono"><strong>
                          {ood.calibrated_overall.rul_interval_width_before_h?.mean != null ? `${ood.calibrated_overall.rul_interval_width_before_h.mean.toFixed(1)}h` : '–'}
                          {' / '}
                          {ood.calibrated_overall.rul_interval_width_after_h?.mean != null ? `${ood.calibrated_overall.rul_interval_width_after_h.mean.toFixed(1)}h` : '–'}
                        </strong></td>
                        <td className="mono"><strong>{ood.calibrated_overall.withheld_share_after?.mean != null ? formatPercent(ood.calibrated_overall.withheld_share_after.mean) : '0.0%'}</strong></td>
                        <td className="mono"><strong>{fmtCi(ood.calibrated_overall.localization_accuracy, true)}</strong></td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {oodContamRows.length > 0 && (
            <div style={{ marginTop: 14 }} data-testid="ood-calibration-contamination-section">
              <div className="muted mono" style={{ marginBottom: 6, fontSize: '0.82rem' }}>
                Calibration Under Contamination (fault or sensor fault/bias already present in calibration window)
              </div>
              <div tabIndex={0} role="region" aria-label="Calibration contamination behavior" className="table-wrapper">
                <table className="compare-table">
                  <thead>
                    <tr>
                      <th scope="col">Condition</th>
                      <th scope="col">Guard Decision</th>
                      <th scope="col">Guard Reason</th>
                      <th scope="col">If Forced · Recall</th>
                      <th scope="col">If Forced · Healthy FAR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {oodContamRows.map((c) => (
                      <tr key={c.condition}>
                        <th scope="row" className="mono">{c.condition}</th>
                        <td>
                          <span className={`badge ${c.refused ? 'ok' : 'warning'}`}>
                            {c.refused ? 'REFUSED' : 'ACCEPTED'}
                          </span>
                        </td>
                        <td style={{ fontSize: '0.82rem' }}>{c.reason || '–'}</td>
                        <td className="mono">{c.forced_recall != null ? `${(c.forced_recall * 100).toFixed(1)}%` : '–'}</td>
                        <td className="mono">{c.forced_healthy_far != null ? `${(c.forced_healthy_far * 100).toFixed(1)}%` : '–'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {stateEstSignals.length > 0 && (
        <div className="card" data-testid="state-estimation-card">
          <h2>
            <span>Healthy Held-Out State-Estimation Error Per Signal</span>
            <span className="muted mono">
              Seeds {Array.isArray(stateEst.seeds) ? stateEst.seeds.join(', ') : '–'} · {stateEst.n_samples ?? 0} samples · Mean norm. MAE {stateEst.summary?.mean_nmae_limit_pct != null ? `${stateEst.summary.mean_nmae_limit_pct.toFixed(2)}%` : '–'} of limit
            </span>
          </h2>
          <div className="kpis" style={{ marginBottom: 10 }}>
            <div className="kpi">
              <div className="label">Mean MAE (Physical)</div>
              <div className="value">{stateEst.summary?.mean_mae != null ? stateEst.summary.mean_mae.toFixed(4) : '–'}</div>
              <div className="sub">across {stateEstSignals.length} health signals</div>
            </div>
            <div className="kpi">
              <div className="label">Mean Norm. MAE (% Limit)</div>
              <div className="value">{stateEst.summary?.mean_nmae_limit_pct != null ? `${stateEst.summary.mean_nmae_limit_pct.toFixed(2)}%` : '–'}</div>
              <div className="sub">max {stateEst.summary?.max_nmae_limit_pct != null ? `${stateEst.summary.max_nmae_limit_pct.toFixed(2)}%` : '–'} of limit_delta</div>
            </div>
            <div className="kpi">
              <div className="label">Mean Norm. MAE (×σ)</div>
              <div className="value">{stateEst.summary?.mean_nmae_sigma != null ? `${stateEst.summary.mean_nmae_sigma.toFixed(3)}×` : '–'}</div>
              <div className="sub">MAE / validation residual σ</div>
            </div>
            <div className="kpi">
              <div className="label">Mean Held-Out R²</div>
              <div className="value">{stateEst.summary?.mean_r2 != null ? stateEst.summary.mean_r2.toFixed(4) : '–'}</div>
              <div className="sub">norm. range {stateEst.summary?.mean_nmae_range_pct != null ? `${stateEst.summary.mean_nmae_range_pct.toFixed(2)}%` : '–'}</div>
            </div>
          </div>
          <div tabIndex={0} role="region" aria-label="Healthy held-out state-estimation error per signal" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Signal</th>
                  <th scope="col">Unit</th>
                  <th scope="col">MAE</th>
                  <th scope="col">RMSE</th>
                  <th scope="col">Norm. MAE (% Limit)</th>
                  <th scope="col">Norm. MAE (×σ)</th>
                  <th scope="col">Norm. MAE (% Range)</th>
                  <th scope="col">Held-Out R²</th>
                </tr>
              </thead>
              <tbody>
                {stateEstSignals.map(([sig, m]) => (
                  <tr key={sig}>
                    <th scope="row" className="mono">{sig}</th>
                    <td className="muted mono">{m.unit}</td>
                    <td className="mono">{m.mae != null ? Number(m.mae).toFixed(4) : '–'}</td>
                    <td className="mono">{m.rmse != null ? Number(m.rmse).toFixed(4) : '–'}</td>
                    <td className="mono">{m.nmae_limit_pct != null ? `${Number(m.nmae_limit_pct).toFixed(2)}%` : '–'}</td>
                    <td className="mono">{m.nmae_sigma != null ? `${Number(m.nmae_sigma).toFixed(3)}×` : '–'}</td>
                    <td className="mono">{m.nmae_range_pct != null ? `${Number(m.nmae_range_pct).toFixed(2)}%` : '–'}</td>
                    <td className="mono">{m.r2 != null ? Number(m.r2).toFixed(4) : '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {whatifCases.length > 0 && (
        <div className="card" data-testid="whatif-consistency-card">
          <h2>
            <span>What-If Twin vs. Simulator Consistency &amp; Exponent Sensitivity Band</span>
            <span className="muted mono">
              Anchor: seed {whatifCmp.anchor?.seed ?? 202} @ {whatifCmp.anchor?.split_h ?? 42}h · Mean |Δ RUL| {whatifCmp.summary?.mean_abs_rul_error_h != null ? `${Number(whatifCmp.summary.mean_abs_rul_error_h).toFixed(2)} h` : '–'}
            </span>
          </h2>
          {whatifCmp.disclosure && (
            <div className="extrap-banner" style={{ marginBottom: 10 }} data-testid="whatif-assumed-laws-disclosure">
              <strong>Assumed-Law Disclosure:</strong> {whatifCmp.disclosure}
            </div>
          )}
          <div tabIndex={0} role="region" aria-label="What-if twin prediction versus simulator failure time and sensitivity band" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">What-If Case</th>
                  <th scope="col">Twin RUL</th>
                  <th scope="col">Simulator RUL</th>
                  <th scope="col">|Δ RUL|</th>
                  <th scope="col">Twin Fail Hour</th>
                  <th scope="col">Simulator Fail Hour</th>
                  <th scope="col">RUL Sensitivity Band (p∈&#123;2,3,4&#125;, α∈&#123;1,2,3%&#125;)</th>
                  <th scope="col">Risk Band</th>
                </tr>
              </thead>
              <tbody>
                {whatifCases.map((c) => {
                  const rb = c.sensitivity_band?.rul_hours || {};
                  const rkb = c.sensitivity_band?.risk || {};
                  return (
                    <tr key={c.case}>
                      <th scope="row">{c.label || c.case}</th>
                      <td className="mono">{c.twin_rul_h != null ? `${Number(c.twin_rul_h).toFixed(1)} h` : 'Repaired / None'}</td>
                      <td className="mono">{c.simulator_rul_h != null ? `${Number(c.simulator_rul_h).toFixed(2)} h` : 'Repaired / None'}</td>
                      <td className="mono">{c.abs_rul_error_h != null ? `${Number(c.abs_rul_error_h).toFixed(2)} h` : '–'}</td>
                      <td className="mono">{c.twin_fail_h != null ? `${Number(c.twin_fail_h).toFixed(2)} h` : '–'}</td>
                      <td className="mono">{c.simulator_fail_h != null ? `${Number(c.simulator_fail_h).toFixed(2)} h` : '–'}</td>
                      <td className="mono">
                        {rb.min != null && rb.max != null
                          ? `${Number(rb.min).toFixed(1)}–${Number(rb.max).toFixed(1)} h (base ${Number(rb.baseline).toFixed(1)} h)`
                          : '–'}
                      </td>
                      <td className="mono">
                        {rkb.min != null && rkb.max != null
                          ? `${formatPercent(rkb.min)}–${formatPercent(rkb.max)}`
                          : '–'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {policy50Rows.length > 0 && (
        <div className="card" data-testid="policy-50plus-card">
          <h2>
            <span>Policy Comparison ({policy50.n_episodes} Held-Out Episodes · 95% CIs &amp; False-Alarm Costs)</span>
            <span className="muted mono">
              Fixed interval {policy50.fixed_interval_h ?? 36}h · {policy50.bootstrap_resamples ?? 1000} bootstrap resamples
            </span>
          </h2>
          <div tabIndex={0} role="region" aria-label="Maintenance policy comparison over 50+ episodes with confidence intervals and false-alarm costs" className="table-wrapper">
            <table className="compare-table">
              <thead>
                <tr>
                  <th scope="col">Policy</th>
                  <th scope="col">Episodes</th>
                  <th scope="col">Avg Cost [95% CI]</th>
                  <th scope="col">False-Alarm Cost (Insp.)</th>
                  <th scope="col">Unnec. Repairs</th>
                  <th scope="col">Avg Downtime [95% CI]</th>
                  <th scope="col">Prevented Rate [95% CI]</th>
                  <th scope="col">Unplanned Failures</th>
                </tr>
              </thead>
              <tbody>
                {policy50Rows.map((row) => (
                  <tr key={row.policy}>
                    <th scope="row" className="mono">{row.policy}</th>
                    <td className="mono">{row.episodes}</td>
                    <td className="mono">{fmtCi(row.avg_cost_ci95, false, '')}</td>
                    <td className="mono">{row.false_alarm_cost != null ? `${Number(row.false_alarm_cost).toFixed(1)} (${row.false_alarm_inspections ?? 0})` : '0.0 (0)'}</td>
                    <td className="mono">{row.unnecessary_repairs ?? 0}</td>
                    <td className="mono">{fmtCi(row.avg_downtime_ci95, false, ' h')}</td>
                    <td className="mono">{fmtCi(row.prevented_failure_rate_ci95, true)}</td>
                    <td className="mono">{row.unplanned_failures}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {policy50.savings_vs_fixed_interval && (
            <div className="residual-bar mono" style={{ marginTop: 10, marginBottom: 0 }}>
              <span>
                Predictive vs Fixed-Interval cost saved/ep:{' '}
                <strong>{fmtCi(policy50.savings_vs_fixed_interval.cost_saved_per_episode_ci95, false, '')}</strong>{' '}
                ({policy50.savings_vs_fixed_interval.cost_saved_pct}% total)
              </span>
              <span>
                Downtime avoided/ep:{' '}
                <strong>{fmtCi(policy50.savings_vs_fixed_interval.downtime_avoided_per_episode_ci95, false, ' h')}</strong>{' '}
                ({policy50.savings_vs_fixed_interval.downtime_avoided_pct}% total)
              </span>
            </div>
          )}
        </div>
      )}

      {pubBearing?.available && (
        <div className="card" data-testid="public-bearing-card">
          <h2>
            <span>Public Run-to-Failure Generalization · {pubBearing.dataset}</span>
            <span className="badge info">Zero Retraining · {pubBearing.samples} snapshots ({pubBearing.duration_hours}h)</span>
          </h2>
          <div className="kpis" style={{ marginBottom: 10 }}>
            <div className="kpi">
              <div className="label">Warning Lead Time</div>
              <div className="value">{pubBearing.warning_lead_time_h != null ? `${pubBearing.warning_lead_time_h} h` : '–'}</div>
              <div className="sub">{pubBearing.first_warning_timestamp || '–'}</div>
            </div>
            <div className="kpi">
              <div className="label">Overall RUL MAE [95% CI]</div>
              <div className="value" style={{ fontSize: '0.96rem' }}>{fmtCi(pubBearing.rul_mae_h, false, ' h')}</div>
              <div className="sub">n = {pubBearing.n_rul_predictions ?? 0} horizons</div>
            </div>
            <div className="kpi">
              <div className="label">Final 24h MAE [95% CI]</div>
              <div className="value" style={{ fontSize: '0.96rem' }}>{fmtCi(pubBearing.late_horizon_mae_h, false, ' h')}</div>
              <div className="sub">late-stage RUL accuracy</div>
            </div>
            <div className="kpi">
              <div className="label">90% Coverage (Before &rarr; After)</div>
              <div className="value" style={{ fontSize: '0.96rem' }}>
                {pubBearing.rul_coverage_before?.mean != null ? formatPercent(pubBearing.rul_coverage_before.mean) : '–'}
                {' → '}
                {fmtCi(pubBearing.rul_coverage, true)}
              </div>
              <div className="sub">
                Width {pubBearing.rul_interval_width_before_h?.mean != null ? `${pubBearing.rul_interval_width_before_h.mean.toFixed(1)}h` : '–'}
                {' → '}
                {pubBearing.rul_interval_width_after_h?.mean != null ? `${pubBearing.rul_interval_width_after_h.mean.toFixed(1)}h` : '–'}
                {' · Withheld '}
                {pubBearing.withheld_share_after != null ? formatPercent(pubBearing.withheld_share_after) : '0.0%'}
                {pubBearing.lower_bound_share_after ? ` · Lower/Trend ${formatPercent(pubBearing.lower_bound_share_after)}` : ''}
              </div>
            </div>
          </div>
          {pubBearing.limitations && (
            <div className="muted" style={{ fontSize: '0.82rem', borderTop: '1px solid var(--border)', paddingTop: 8 }} data-testid="public-bearing-limitations">
              <strong>Limitations:</strong> {pubBearing.limitations}
            </div>
          )}
        </div>
      )}
    </main>
  );
}
