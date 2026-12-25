import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../../src/api.js';
import * as reportUtils from '../../src/utils/report.js';
import Evaluation from '../../src/pages/Evaluation.jsx';

afterEach(() => vi.restoreAllMocks());

describe('Evaluation Evidence page', () => {
  it('renders offline A1/A2/A3 tables, live episodes, reliability curve, confusion matrix, S1-S7 badges, latency histogram, and exports PDF', async () => {
    vi.spyOn(api, 'getMetrics').mockResolvedValue({
      samples: 45,
      precision: 1.0,
      recall: 0.95,
      f1: 0.974,
      false_alarm_rate: 0.0,
      detection_latency_s: 360.0,
      rul_mae_h: 2.1,
      warning_lead_time_h: 28.0,
      api_p95_ms: 14.2,
      cycle_p95_ms: 52.0,
    });
    vi.spyOn(api, 'getRulVsTruth').mockResolvedValue({
      series: [{ tick: 10, predicted_p10: 22, predicted_p50: 26, predicted_p90: 30, truth_rul: 25 }],
      summary: { mae_h: 1.0, coverage: 1.0, n: 1 },
    });
    vi.spyOn(api, 'getBenchmark').mockResolvedValue({
      a1_monitoring: { bearing_wear: { precision: 1.0, recall: 0.99, f1: 0.995, false_alarms_per_day: 0.0, delay_min: 21 } },
      a2_prediction: { bearing_wear: { lead_time_h: 29.8, mae: 2.0, coverage: 1.0, brier_score: 0.06 } },
      a3_whatif: {
        policy_comparison: {
          table: [
            { policy: 'run_to_failure', episodes: 10, total_cost: 400, avg_cost_per_episode: 40, total_downtime_h: 192, unplanned_failures: 8, prevented_failure_rate: 0 },
            { policy: 'predictive', episodes: 10, total_cost: 40, avg_cost_per_episode: 4, total_downtime_h: 32, unplanned_failures: 0, prevented_failure_rate: 1 },
          ],
        },
        decision_metrics: { outcome_mae: 0.1317, downtime_avoided_h: 20.0, timing_margin_h: 9.35, maintained_before_failure: true, response_time_ms: 23.0 },
      },
      diagnosis_calibration: {
        ece: 0.0078,
        top_class_brier_calibrated: 0.0106,
        reliability_bins: [
          { bin_lower: 0.0, bin_upper: 0.2, count: 0, mean_predicted_prob: null, observed_frequency: null },
          { bin_lower: 0.2, bin_upper: 0.4, count: 0, mean_predicted_prob: null, observed_frequency: null },
          { bin_lower: 0.4, bin_upper: 0.6, count: 1, mean_predicted_prob: 0.51, observed_frequency: 0.0 },
          { bin_lower: 0.6, bin_upper: 0.8, count: 1, mean_predicted_prob: 0.75, observed_frequency: 1.0 },
          { bin_lower: 0.8, bin_upper: 1.0, count: 300, mean_predicted_prob: 0.99, observed_frequency: 0.99 },
        ],
      },
      live_metrics: {
        overall: { precision: 0.997, recall: 0.975, false_alarm_rate: 0.002, preonset_false_positives: 0, rul_mae_h: { mean: 2.27 }, coverage: { mean: 0.969 } },
      },
      localization: { total_runs: 9, detected_faults: 9, correct_localizations: 9, accuracy: 1.0 },
      robustness: { passed: 6, total: 6 },
      latency: { sync_latency: { count: 100, median_ms: 69.9, p95_ms: 95.7, worst_ms: 138.9, target_ms: 1000 } },
      stress_tests: {
        total_required: 7,
        passed: 7,
        tests: {
          S1: { description: 'Sudden fault alert', passed: true, details: 'ok' },
          S7: { description: 'Extreme extrapolation', passed: true, details: 'ok' },
        },
      },
    });
    vi.spyOn(api, 'getLiveEvaluation').mockResolvedValue({
      engine_mode: 'twinforge',
      overall: { precision: 1.0, recall: 0.95, f1: 0.974, false_alarm_rate: 0.0, rul_mae_h: 2.1, rul_coverage: 0.95, warning_lead_time_h: 28.0, brier_score: 0.03 },
      per_episode: [
        { episode: 1, scenario: 'bearing_wear', samples: 45, tp: 20, fp: 0, fn: 1, tn: 24, precision: 1.0, recall: 0.952, f1: 0.976, rul_mae_h: 2.1, rul_coverage: 0.95, warning_lead_time_h: 28.0 },
      ],
      confusion_matrix: { tp: 20, fp: 0, fn: 1, tn: 24, total: 45, accuracy: 0.9778 },
      reliability_bins: [
        { bin_lower: 0.0, bin_upper: 0.2, count: 24, mean_predicted_prob: 0.04, observed_frequency: 0.0 },
        { bin_lower: 0.2, bin_upper: 0.4, count: 0, mean_predicted_prob: null, observed_frequency: null },
        { bin_lower: 0.4, bin_upper: 0.6, count: 5, mean_predicted_prob: 0.5, observed_frequency: 0.6 },
        { bin_lower: 0.6, bin_upper: 0.8, count: 8, mean_predicted_prob: 0.7, observed_frequency: 0.8 },
        { bin_lower: 0.8, bin_upper: 1.0, count: 8, mean_predicted_prob: 0.92, observed_frequency: 1.0 },
      ],
      latency: {
        ingest_to_ws_ms: { count: 45, p50_ms: 48.0, p95_ms: 88.2, p99_ms: 96.5, max_ms: 102.1, histogram: [{ bin: '30-60ms', count: 30 }, { bin: '60-120ms', count: 15 }] },
        api_ms: { count: 12, p50_ms: 5.0, p95_ms: 14.2, p99_ms: 16.0, max_ms: 18.0 },
        cycle_ms: { count: 45, p50_ms: 35.0, p95_ms: 52.0, p99_ms: 60.0, max_ms: 64.0 },
      },
    });
    vi.spyOn(api, 'getTrainingReport').mockResolvedValue({ available: false });
    const pdfSpy = vi.spyOn(reportUtils, 'exportEvidencePdf').mockImplementation(() => new Uint8Array([37, 80, 68, 70]));

    render(<Evaluation />);

    await waitFor(() => expect(screen.getByTestId('evidence-page')).toBeInTheDocument());
    expect(screen.getByTestId('ground-truth-only-label')).toHaveTextContent(/Ground Truth/i);
    expect(screen.getByTestId('offline-vs-live-table')).toBeInTheDocument();
    expect(screen.getByTestId('a3-policy-evidence')).toHaveTextContent('predictive');
    expect(screen.getByTestId('live-episodes-table')).toHaveTextContent('bearing_wear');
    expect(screen.getByTestId('reliability-curve-card')).toBeInTheDocument();
    expect(screen.getByTestId('confusion-matrix-card')).toHaveTextContent('TP: 20');
    expect(screen.getByTestId('stress-badge-S1')).toHaveTextContent('PASS');
    expect(screen.getByTestId('latency-histogram-card')).toHaveTextContent('Live Ingest -> WS Push');
    expect(screen.queryByText(/Centrifugal Pump Scenario Verification Matrix/i)).not.toBeInTheDocument();

    await userEvent.click(screen.getByTestId('export-evidence-pdf-btn'));
    expect(pdfSpy).toHaveBeenCalledTimes(1);
  });
});
