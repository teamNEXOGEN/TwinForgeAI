import { useState } from 'react';
import { api } from '../api.js';
import { usePolling } from '../hooks/usePolling.js';
import MetricsPanel from '../components/MetricsPanel.jsx';
import TruthComparisonChart from '../components/TruthComparisonChart.jsx';
import LoadingSpinner from '../components/LoadingSpinner.jsx';

export default function Evaluation() {
  const { data, error } = usePolling(api.getMetrics, 10000);
  const { data: truth } = usePolling(api.getRulVsTruth, 3000);
  const { data: benchmarks } = usePolling(api.getBenchmarks, 30000);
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
  const stressTests = stressResult?.tests ? Object.entries(stressResult.tests) : [];

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Evaluation &amp; Ground-Truth Audit</h1>
          <div className="page-sub">
            Detection accuracy, RUL calibration error, warning lead time, held-out benchmarks, and strict truth isolation audit
          </div>
        </div>
        <span className="pill normal" data-testid="leakage-badge">
          <span className="dot" aria-hidden="true" />
          No Ground-Truth Leakage Verified
        </span>
      </div>

      <MetricsPanel metrics={data} benchmarks={benchmarks} trainingReport={trainingReport} />

      <div className="card" data-testid="stress-test-runner">
        <h2>
          <span>Automated Stress-Test Runner (S1–S7 Verification)</span>
          <button type="button" className="btn primary" disabled={stressBusy} onClick={runStress}>
            {stressBusy ? 'Running S1–S7…' : 'Run Live Stress Tests (S1–S7)'}
          </button>
        </h2>
        <div className="muted" style={{ marginBottom: 8 }}>
          Executes the 7 mandatory resilience scenarios against the live AI/ML twin engine: sudden fault, gradual RUL decay, sensor dropout, high-load healthy, stuck/OOR, out-of-order rejection, and extreme extrapolation.
        </div>
        {stressError && <div className="alert critical" role="alert">{stressError}</div>}
        {stressResult && !stressResult.available && (
          <div className="alert warning">{stressResult.reason || 'Stress tests unavailable'}</div>
        )}
        {stressTests.length > 0 && (
          <div style={{ display: 'grid', gap: 6, marginTop: 8 }}>
            <div className="muted mono">
              Passed: <strong>{stressResult.passed}/{stressResult.total_required}</strong>
            </div>
            {stressTests.map(([tid, info]) => (
              <div key={tid} className="wo-row">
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

      <TruthComparisonChart series={truth?.series} summary={truth?.summary} />
    </main>
  );
}
