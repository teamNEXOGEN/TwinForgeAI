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
      ood_evaluation: {
        total_fault_episodes: 30,
        bootstrap_resamples: 1000,
        honest_findings: 'Zero-shot OOD evaluation elevates healthy FAR under sensor_bias.',
        per_regime: {
          noise_x15: {
            healthy_false_alarm_rate: { mean: 0.0, ci95_low: 0.0, ci95_high: 0.0, n: 5 },
            precision: { mean: 0.99, ci95_low: 0.97, ci95_high: 1.0, n: 5 },
            recall: { mean: 0.94, ci95_low: 0.89, ci95_high: 0.98, n: 5 },
            delay_min: { mean: 110.0, ci95_low: 60.0, ci95_high: 165.0, n: 5 },
            rul_mae_h: { mean: 3.1, ci95_low: 2.2, ci95_high: 4.1, n: 5 },
            rul_coverage: { mean: 0.88, ci95_low: 0.78, ci95_high: 0.96, n: 5 },
            localization_accuracy: { mean: 0.8, ci95_low: 0.4, ci95_high: 1.0, n: 5 },
          },
        },
        overall: {
          healthy_false_alarm_rate: { mean: 0.02, ci95_low: 0.0, ci95_high: 0.05, n: 30 },
          precision: { mean: 0.92, ci95_low: 0.87, ci95_high: 0.97, n: 30 },
          recall: { mean: 0.89, ci95_low: 0.84, ci95_high: 0.94, n: 30 },
          delay_min: { mean: 120.0, ci95_low: 90.0, ci95_high: 150.0, n: 30 },
          rul_mae_h: { mean: 4.2, ci95_low: 3.1, ci95_high: 5.4, n: 30 },
          rul_coverage: { mean: 0.76, ci95_low: 0.65, ci95_high: 0.86, n: 30 },
          localization_accuracy: { mean: 0.83, ci95_low: 0.7, ci95_high: 0.96, n: 30 },
        },
        calibrated_per_regime: {
          noise_x15: {
            healthy_false_alarm_rate: { mean: 0.0, ci95_low: 0.0, ci95_high: 0.0, n: 20 },
            precision: { mean: 0.995, ci95_low: 0.98, ci95_high: 1.0, n: 20 },
            recall: { mean: 0.96, ci95_low: 0.92, ci95_high: 0.99, n: 20 },
            delay_min: { mean: 72.0, ci95_low: 45.0, ci95_high: 105.0, n: 20 },
            rul_mae_h: { mean: 2.1, ci95_low: 1.5, ci95_high: 2.8, n: 20 },
            rul_coverage: { mean: 0.92, ci95_low: 0.85, ci95_high: 0.98, n: 20 },
            localization_accuracy: { mean: 0.95, ci95_low: 0.85, ci95_high: 1.0, n: 20 },
          },
        },
        calibrated_overall: {
          healthy_false_alarm_rate: { mean: 0.002, ci95_low: 0.0, ci95_high: 0.01, n: 120 },
          precision: { mean: 0.985, ci95_low: 0.96, ci95_high: 1.0, n: 120 },
          recall: { mean: 0.95, ci95_low: 0.92, ci95_high: 0.98, n: 120 },
          delay_min: { mean: 80.0, ci95_low: 60.0, ci95_high: 102.0, n: 120 },
          rul_mae_h: { mean: 2.4, ci95_low: 1.9, ci95_high: 3.0, n: 120 },
          rul_coverage: { mean: 0.9, ci95_low: 0.84, ci95_high: 0.95, n: 120 },
          localization_accuracy: { mean: 0.92, ci95_low: 0.86, ci95_high: 0.97, n: 120 },
        },
        calibration_contamination: [
          { condition: 'active_fault_bearing_wear', refused: true, reason: 'Refusing calibration: non-stationary trend detected', forced_recall: 0.42, forced_healthy_far: 0.0 },
        ],
      },
      public_bearing: {
        available: true,
        dataset: 'NASA IMS Bearing Run-to-Failure (Set 2, Bearing 1)',
        loader: "load_public_dataset('nasa_ims', 'data/raw/nasa_ims_bearing_set2.csv')",
        samples: 982,
        duration_hours: 163.5,
        first_warning_timestamp: '2004-02-16 14:22:39',
        warning_lead_time_h: 63.67,
        n_rul_predictions: 35,
        rul_mae_h: { mean: 14.04, ci95_low: 10.2, ci95_high: 17.8, n: 35 },
        late_horizon_mae_h: { mean: 3.8, ci95_low: 2.1, ci95_high: 5.9, n: 15 },
        rul_coverage: { mean: 0.343, ci95_low: 0.2, ci95_high: 0.51, n: 35 },
        limitations: 'NASA IMS records vibration-only 10-min snapshots under constant radial load with missing thermal/flow channels.',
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
    expect(screen.getByTestId('ood-evaluation-card')).toHaveTextContent('noise_x15');
    expect(screen.getByTestId('ood-calibrated-section')).toHaveTextContent('Overall OOD (Calibrated)');
    expect(screen.getByTestId('ood-calibration-contamination-section')).toHaveTextContent('REFUSED');
    expect(screen.getByTestId('public-bearing-card')).toHaveTextContent('NASA IMS Bearing Run-to-Failure');
    expect(screen.getByTestId('public-bearing-limitations')).toHaveTextContent('missing thermal/flow channels');
    expect(screen.queryByText(/Centrifugal Pump Scenario Verification Matrix/i)).not.toBeInTheDocument();

    await userEvent.click(screen.getByTestId('export-evidence-pdf-btn'));
    expect(pdfSpy).toHaveBeenCalledTimes(1);
  });
});
