import { useState } from 'react';
import { api } from '../api.js';
import { buildReportHtml, downloadFile } from '../utils/report.js';

export default function ExportReportButton({ state, recommendation }) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    let metrics = null;
    try { metrics = await api.getMetrics(); } catch { /* report still useful without metrics */ }
    const html = buildReportHtml({ state, recommendation, metrics });
    downloadFile(`TwinForgeAI-report-${Date.now()}.html`, html);
    setBusy(false);
  };
  return <button className="btn" disabled={busy || !state} onClick={run}>{busy ? 'Exporting…' : 'Export report'}</button>;
}
