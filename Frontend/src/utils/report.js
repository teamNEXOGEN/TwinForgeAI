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

function pdfSafeText(str) {
  return String(str ?? '-')
    .replace(/→/g, '->')
    .replace(/[–—]/g, '-')
    .replace(/°/g, ' deg ')
    .replace(/²/g, '^2')
    .replace(/³/g, '^3')
    .replace(/σ/g, 'sigma')
    .replace(/[^\x20-\x7e]/g, '?')
    .replace(/\\/g, '\\\\')
    .replace(/\(/g, '\\(')
    .replace(/\)/g, '\\)');
}

function fmtPdfVal(v, digits = 2, suffix = '') {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '-';
  return `${Number(v).toFixed(digits)}${suffix}`;
}

/**
 * Build a valid multi-page PDF-1.4 document (pure JS, zero dependencies) summarizing
 * all TwinForgeAI offline + live evaluation evidence.
 */
export function buildEvidencePdf({
  liveEval,
  metrics,
  benchmark,
  truthSummary,
  stressResult,
  generatedAt = new Date(),
}) {
  const lines = [];
  const push = (text = '', bold = false) => lines.push({ text: String(text), bold });
  const wrapPush = (prefix, body, maxLen = 88) => {
    const words = String(body || '').split(/\s+/);
    let cur = prefix;
    for (const w of words) {
      if ((cur + ' ' + w).length > maxLen) {
        push(cur);
        cur = '  ' + w;
      } else {
        cur = cur ? `${cur} ${w}` : w;
      }
    }
    if (cur) push(cur);
  };

  push('TwinForgeAI - Centrifugal Water Pump Evidence & Ground-Truth Audit', true);
  push(`Generated: ${generatedAt.toISOString()}   Engine: ${liveEval?.engine_mode || 'twinforge'}`);
  push('Notice: GROUND TRUTH IS FOR EVALUATION ONLY - NEVER FED TO PREDICTION PIPELINE.', true);
  push('');

  const offLive = benchmark?.live_metrics?.overall || {};
  const liveOverall = liveEval?.overall || {};
  push('1. Offline vs Live Comparison (Matched Units)', true);
  push(`  Precision (%)      : Offline ${fmtPdfVal(offLive.precision != null ? offLive.precision * 100 : null, 1, '%')}  |  Live ${fmtPdfVal(liveOverall.precision != null ? liveOverall.precision * 100 : metrics?.precision != null ? metrics.precision * 100 : null, 1, '%')}`);
  push(`  Recall (%)         : Offline ${fmtPdfVal(offLive.recall != null ? offLive.recall * 100 : null, 1, '%')}  |  Live ${fmtPdfVal(liveOverall.recall != null ? liveOverall.recall * 100 : metrics?.recall != null ? metrics.recall * 100 : null, 1, '%')}`);
  push(`  False Alarm Rate   : Offline ${fmtPdfVal(offLive.false_alarm_rate != null ? offLive.false_alarm_rate * 100 : null, 2, '%')}  |  Live ${fmtPdfVal(liveOverall.false_alarm_rate != null ? liveOverall.false_alarm_rate * 100 : metrics?.false_alarm_rate != null ? metrics.false_alarm_rate * 100 : null, 2, '%')}`);
  push(`  RUL MAE (h)        : Offline ${fmtPdfVal(offLive.rul_mae_h?.mean, 2, ' h')}  |  Live ${fmtPdfVal(liveOverall.rul_mae_h ?? truthSummary?.mae_h, 2, ' h')}`);
  push(`  90% Coverage (%)   : Offline ${fmtPdfVal(offLive.coverage?.mean != null ? offLive.coverage.mean * 100 : null, 1, '%')}  |  Live ${fmtPdfVal((liveOverall.rul_coverage ?? truthSummary?.coverage) != null ? (liveOverall.rul_coverage ?? truthSummary?.coverage) * 100 : null, 1, '%')}`);
  push('');

  const a1 = benchmark?.a1_monitoring || {};
  const a2 = benchmark?.a2_prediction || {};
  const modes = Object.keys(a2);
  if (modes.length > 0) {
    push('2. A1 & A2 Held-Out Benchmarks (Seeds 201-210)', true);
    for (const m of modes) {
      const d = a1[m] || {};
      const p = a2[m] || {};
      push(`  ${m.padEnd(20)} F1=${fmtPdfVal(d.f1, 3)}  FA/d=${fmtPdfVal(d.false_alarms_per_day, 2)}  Lead=${fmtPdfVal(p.lead_time_h, 1, 'h')}  MAE=${fmtPdfVal(p.mae, 2, 'h')}  Cov=${fmtPdfVal(p.coverage != null ? p.coverage * 100 : null, 0, '%')}  Brier=${fmtPdfVal(p.brier_score, 3)}`);
    }
    push('');
  }

  const policies = benchmark?.a3_whatif?.policy_comparison?.table || [];
  if (policies.length > 0) {
    push('3. A3 Policy Comparison & Decision Metrics', true);
    for (const row of policies) {
      push(`  ${String(row.policy).padEnd(16)} Cost=${fmtPdfVal(row.total_cost, 1)}  Downtime=${fmtPdfVal(row.total_downtime_h, 1, 'h')}  Unplanned=${row.unplanned_failures}  Prevented=${fmtPdfVal(row.prevented_failure_rate != null ? row.prevented_failure_rate * 100 : null, 1, '%')}`);
    }
    const dm = benchmark?.a3_whatif?.decision_metrics || {};
    push(`  Decision Audit: outcome_mae=${fmtPdfVal(dm.outcome_mae, 4)}  downtime_avoided=${fmtPdfVal(dm.downtime_avoided_h, 1, 'h')}  margin=${fmtPdfVal(dm.timing_margin_h, 2, 'h')}  before_fail=${dm.maintained_before_failure}`);
    push('');
  }

  const se = benchmark?.state_estimation;
  if (se?.per_signal) {
    push(`3b. Healthy Held-Out State Estimation (n=${se.n_samples || 0})`, true);
    for (const [sig, m] of Object.entries(se.per_signal)) {
      push(`  ${sig.padEnd(20)} MAE=${fmtPdfVal(m.mae, 4)} ${String(m.unit || '').padEnd(7)} NormLimit=${fmtPdfVal(m.nmae_limit_pct, 2, '%')}  NormSigma=${fmtPdfVal(m.nmae_sigma, 3, 'x')}  R2=${fmtPdfVal(m.r2, 4)}`);
    }
    push('');
  }

  const wic = benchmark?.whatif_consistency;
  if (Array.isArray(wic?.cases) && wic.cases.length > 0) {
    push('3c. What-If Twin vs Simulator Consistency (Assumed Laws)', true);
    wrapPush('  Disclosure: ', wic.disclosure || '');
    for (const c of wic.cases) {
      const rb = c.sensitivity_band?.rul_hours || {};
      push(`  ${String(c.case).padEnd(18)} TwinRUL=${fmtPdfVal(c.twin_rul_h, 1, 'h')}  SimRUL=${fmtPdfVal(c.simulator_rul_h, 2, 'h')}  |dRUL|=${fmtPdfVal(c.abs_rul_error_h, 2, 'h')}  SensBand=[${fmtPdfVal(rb.min, 1)}, ${fmtPdfVal(rb.max, 1)}]h`);
    }
    push('');
  }

  const p50 = benchmark?.policy_50plus;
  if (Array.isArray(p50?.table) && p50.table.length > 0) {
    push(`3d. Policy Comparison (${p50.n_episodes} Episodes, 95% CIs, False-Alarm Costs)`, true);
    for (const row of p50.table) {
      const cc = row.avg_cost_ci95 || {};
      push(`  ${String(row.policy).padEnd(16)} AvgCost=${fmtPdfVal(cc.mean, 2)} [${fmtPdfVal(cc.ci95_low, 2)}, ${fmtPdfVal(cc.ci95_high, 2)}]  FACost=${fmtPdfVal(row.false_alarm_cost, 1)}  Prev=${fmtPdfVal(row.prevented_failure_rate != null ? row.prevented_failure_rate * 100 : null, 1, '%')}`);
    }
    push('');
  }

  const cm = liveEval?.confusion_matrix;
  if (cm) {
    push('4. Live Confusion Matrix & Calibration', true);
    push(`  Confusion Matrix: TP=${cm.tp}  FP=${cm.fp}  FN=${cm.fn}  TN=${cm.tn}  Total=${cm.total}  Accuracy=${fmtPdfVal(cm.accuracy != null ? cm.accuracy * 100 : null, 1, '%')}`);
    const diagCal = benchmark?.diagnosis_calibration || {};
    push(`  Offline Diagnosis Calibration: ECE=${fmtPdfVal(diagCal.ece, 4)}  Brier(cal)=${fmtPdfVal(diagCal.top_class_brier_calibrated, 4)}`);
    push('');
  }

  const stress = stressResult?.tests || benchmark?.stress_tests?.tests || {};
  const stressKeys = Object.keys(stress);
  if (stressKeys.length > 0) {
    push('5. Stress Tests S1-S7 Verification', true);
    for (const tid of stressKeys) {
      const info = stress[tid];
      wrapPush(`  ${tid} [${info.passed ? 'PASS' : 'FAIL'}] `, `${info.description || ''} (${info.details || ''})`);
    }
    push('');
  }

  const latOff = benchmark?.latency || {};
  const wsLat = liveEval?.latency?.ingest_to_ws_ms || {};
  push('6. Latency Percentiles (ms)', true);
  push(`  Offline Sync      : p50=${fmtPdfVal(latOff.sync_latency?.median_ms, 2)}  p95=${fmtPdfVal(latOff.sync_latency?.p95_ms, 2)}  max=${fmtPdfVal(latOff.sync_latency?.worst_ms, 2)}`);
  push(`  Offline What-If   : p50=${fmtPdfVal(latOff.whatif_response?.median_ms, 2)}  p95=${fmtPdfVal(latOff.whatif_response?.p95_ms, 2)}  max=${fmtPdfVal(latOff.whatif_response?.worst_ms, 2)}`);
  push(`  Live Ingest -> WS : n=${wsLat.count ?? 0}  p50=${fmtPdfVal(wsLat.p50_ms, 2)}  p95=${fmtPdfVal(wsLat.p95_ms, 2)}  p99=${fmtPdfVal(wsLat.p99_ms, 2)}  max=${fmtPdfVal(wsLat.max_ms, 2)}`);

  // Paginate lines (52 lines per US Letter page)
  const linesPerPage = 52;
  const pages = [];
  for (let i = 0; i < lines.length; i += linesPerPage) {
    pages.push(lines.slice(i, i + linesPerPage));
  }
  if (pages.length === 0) pages.push([{ text: 'No evaluation data.', bold: false }]);

  // Build PDF objects: 1=Catalog, 2=Pages, 3=FontRegular(/F1), 4=FontBold(/F2), then per-page [PageObj, ContentObj]
  const objects = [];
  const pageObjIds = pages.map((_, idx) => 5 + idx * 2);

  objects.push('1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n');
  objects.push(`2 0 obj\n<< /Type /Pages /Kids [${pageObjIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${pages.length} >>\nendobj\n`);
  objects.push('3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n');
  objects.push('4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >>\nendobj\n');

  pages.forEach((pageLines, pIdx) => {
    const pageId = 5 + pIdx * 2;
    const contentId = pageId + 1;
    const streamCmds = ['BT', '/F1 9.5 Tf', '36 756 Td', '13.5 TL'];
    pageLines.forEach((item, lineIdx) => {
      const font = item.bold ? '/F2' : '/F1';
      const size = item.bold && lineIdx === 0 && pIdx === 0 ? '11' : '9';
      streamCmds.push(`${font} ${size} Tf`);
      streamCmds.push(`(${pdfSafeText(item.text)}) Tj`);
      streamCmds.push('T*');
    });
    streamCmds.push('ET');
    const streamStr = streamCmds.join('\n') + '\n';
    objects.push(`${pageId} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${contentId} 0 R >>\nendobj\n`);
    objects.push(`${contentId} 0 obj\n<< /Length ${streamStr.length} >>\nstream\n${streamStr}endstream\nendobj\n`);
  });

  let pdf = '%PDF-1.4\n';
  const offsets = [0];
  for (const obj of objects) {
    offsets.push(pdf.length);
    pdf += obj;
  }
  const xrefPos = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i <= objects.length; i += 1) {
    pdf += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`;

  const bytes = new Uint8Array(pdf.length);
  for (let i = 0; i < pdf.length; i += 1) {
    bytes[i] = pdf.charCodeAt(i) & 0xff;
  }
  return bytes;
}

export function exportEvidencePdf(payload) {
  const bytes = buildEvidencePdf(payload);
  const ts = (payload?.generatedAt || new Date()).toISOString().slice(0, 10);
  downloadFile(`TwinForgeAI-evidence-${ts}.pdf`, bytes, 'application/pdf');
  return bytes;
}
