import { buildReportHtml } from '../../src/utils/report.js';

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
