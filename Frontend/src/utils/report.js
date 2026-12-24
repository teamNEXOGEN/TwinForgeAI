import { formatHours, formatPercent } from './format.js';
import { computePumpHydraulics } from './pumpMetrics.js';

const esc = (v) => String(v ?? '–').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/** Self-contained HTML snapshot of the current twin state (printable to PDF from the browser). */
export function buildReportHtml({ state, recommendation, metrics, generatedAt = new Date() }) {
  const comps = (state?.components || []).map((c) => `<tr><td>${esc(c.name)}</td><td>${formatPercent(c.health)}</td><td>${esc(c.status)}</td></tr>`).join('');
  const why = (recommendation?.explanation || []).map((e) => `<li>${esc(e)}</li>`).join('');
  const m = metrics ? Object.entries(metrics).filter(([k]) => k !== 'note').map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('') : '';
  const t = state?.telemetry || {};
  const hyd = computePumpHydraulics(t, state?.expected || {});
  const rulText = state?.rul_hours?.p50 != null
    ? `${formatHours(state?.rul_hours?.p10)} / ${formatHours(state?.rul_hours?.p50)} / ${formatHours(state?.rul_hours?.p90)}`
    : (state?.rul_reason === 'healthy' ? 'Healthy, not estimable' : 'No trend yet');
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>TwinForgeAI report</title>
<style>body{font-family:system-ui,sans-serif;max-width:780px;margin:32px auto;color:#111}table{border-collapse:collapse;width:100%;margin:8px 0}td,th{border:1px solid #ccc;padding:6px;text-align:left}h2{margin-top:24px}</style></head><body>
<h1>TwinForgeAI: Centrifugal Water Pump health report</h1><p>Generated ${esc(generatedAt.toISOString())} · Scenario: ${esc(state?.scenario)} · Status: <strong>${esc(state?.status)}</strong></p>
<h2>Summary</h2><table><tr><td>Health score</td><td>${formatPercent(state?.health_score)}</td></tr><tr><td>Anomaly score</td><td>${esc(state?.anomaly_score)}</td></tr><tr><td>Failure risk</td><td>${formatPercent(state?.risk)}</td></tr><tr><td>RUL (P10 / P50 / P90)</td><td>${rulText}</td></tr><tr><td>Load · ambient</td><td>${esc(t.load_pct)}% · ${esc(t.ambient_temp_c)} °C</td></tr><tr><td>Total Dynamic Head (ΔP)</td><td>${hyd.deltaP !== null ? `${esc(hyd.deltaP)} bar (${esc(hyd.headMeters)} m)` : '–'}</td></tr><tr><td>NPSH / Suction status</td><td>${esc(hyd.npshStatus)} (${esc(t.suction_pressure_bar)} bar)</td></tr><tr><td>Est. Hydraulic Power</td><td>${hyd.hydraulicPowerKw !== null ? `${esc(hyd.hydraulicPowerKw)} kW` : '–'}</td></tr></table>
<h2>Components</h2><table><tr><th>Component</th><th>Health</th><th>Status</th></tr>${comps}</table>
<h2>Diagnosis</h2><p>${esc(state?.diagnosis?.label || 'No fault identified')}</p>
<h2>Recommendation</h2><p><strong>${esc(recommendation?.action)}</strong></p><ul>${why}</ul>
${m ? `<h2>Performance metrics</h2><table>${m}</table>` : ''}
</body></html>`;
}

export function downloadFile(filename, content, mime = 'text/html') {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
