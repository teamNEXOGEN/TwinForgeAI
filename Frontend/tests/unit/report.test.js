import { buildEvidencePdf, buildReportHtml } from '../../src/utils/report.js';

const state = { scenario: 'bearing_wear', status: 'critical', health_score: 0.2, anomaly_score: 1, risk: 0.9, rul_hours: { p10: 5, p50: 8, p90: 12 }, telemetry: { load_pct: 60, ambient_temp_c: 28 }, components: [{ name: 'Bearings', health: 0.1, status: 'critical' }], diagnosis: { label: 'Bearing wear' } };

it('builds a self-contained report with key facts', () => {
  const html = buildReportHtml({ state, recommendation: { action: 'Stop and service bearings now', explanation: ['vibration rises'] }, metrics: { f1: 0.9 }, generatedAt: new Date('2026-12-16T00:00:00Z') });
  expect(html).toContain('Bearing wear');
  expect(html).toContain('Stop and service bearings now');
  expect(html).toContain('90%');
  expect(html).toContain('2026-12-16');
});
it('escapes HTML in values', () => {
  const html = buildReportHtml({ state: { ...state, scenario: '<script>x</script>' }, recommendation: {} });
  expect(html).not.toContain('<script>x</script>');
  expect(html).toContain('&lt;script&gt;');
});
it('builds a valid multi-section PDF-1.4 evidence binary', () => {
  const bytes = buildEvidencePdf({
    liveEval: {
      engine_mode: 'twinforge',
      overall: { precision: 1.0, recall: 0.95, false_alarm_rate: 0.0, rul_mae_h: 2.1, rul_coverage: 0.95 },
      confusion_matrix: { tp: 20, fp: 0, fn: 1, tn: 30, total: 51, accuracy: 0.9804 },
      latency: { ingest_to_ws_ms: { count: 10, p50_ms: 42.1, p95_ms: 78.4, p99_ms: 82.0, max_ms: 85.0 } },
    },
    metrics: { precision: 1.0, recall: 0.95, false_alarm_rate: 0.0 },
    benchmark: {
      a1_monitoring: { bearing_wear: { f1: 0.995, false_alarms_per_day: 0.0 } },
      a2_prediction: { bearing_wear: { lead_time_h: 29.8, mae: 2.0, coverage: 1.0, brier_score: 0.06 } },
      a3_whatif: {
        policy_comparison: { table: [{ policy: 'predictive', total_cost: 40, total_downtime_h: 32, unplanned_failures: 0, prevented_failure_rate: 1 }] },
        decision_metrics: { outcome_mae: 0.13, downtime_avoided_h: 20, timing_margin_h: 9.35, maintained_before_failure: true },
      },
      stress_tests: { tests: { S1: { description: 'Sudden fault', passed: true, details: 'ok' } } },
      latency: { sync_latency: { median_ms: 69.9, p95_ms: 95.7, worst_ms: 138.9 } },
    },
    generatedAt: new Date('2026-12-25T00:00:00Z'),
  });
  const text = new TextDecoder('latin1').decode(bytes);
  expect(text.startsWith('%PDF-1.4\n')).toBe(true);
  expect(text).toContain('xref\n');
  expect(text.trimEnd().endsWith('%%EOF')).toBe(true);
  expect(text).toContain('TwinForgeAI - Centrifugal Water Pump Evidence');
  expect(text).toContain('GROUND TRUTH IS FOR EVALUATION ONLY');
});
