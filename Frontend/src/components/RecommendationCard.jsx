import { useState } from 'react';
import ApprovalButtons from './ApprovalButtons.jsx';
import { api } from '../api.js';
import { formatPercent, formatTime } from '../utils/format.js';
import { downloadFile } from '../utils/report.js';
import { COMPONENT_META_V2 } from '../utils/v2Adapter.js';

function formatDeadlineVal(h) {
  const n = Number(h);
  if (!Number.isFinite(n)) return '0';
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

export default function RecommendationCard({
  recommendation,
  onDecide,
  pending,
  decision,
  decideError = null,
  onOpenQueue,
  onWorkOrderCreated,
  selectedComponent = null,
}) {
  const [wo, setWo] = useState(null);
  const [woBusy, setWoBusy] = useState(false);
  const [woErr, setWoErr] = useState(null);
  const [auditBusy, setAuditBusy] = useState(false);

  if (!recommendation) {
    return (
      <div className="card tf-compact-card">
        <h2>Decision rail · Recommendation</h2>
        <div className="muted">Waiting for recommendation…</div>
      </div>
    );
  }

  const r = recommendation;
  const compMeta = selectedComponent ? COMPONENT_META_V2[selectedComponent] : null;
  const targetComp = r.component || null;
  const aligned = Boolean(selectedComponent && targetComp && selectedComponent === targetComp);
  const activeWo = wo || r.work_order || null;
  const topFactors = Array.isArray(r.top_factors) ? r.top_factors.slice(0, 3) : [];
  const maxFactor = Math.max(1, ...topFactors.map((f) => Math.abs(Number(f.value || 0))));
  const hasExplicitActBy = Object.prototype.hasOwnProperty.call(r, 'act_by_hours');
  const actByH = hasExplicitActBy ? r.act_by_hours : (r.optimal_repair_at_h ?? null);
  const showOptimalWindow =
    r.optimal_repair_at_h !== null &&
    r.optimal_repair_at_h !== undefined &&
    r.urgency !== 'normal' &&
    !(hasExplicitActBy && actByH === null);

  const createWo = async () => {
    setWoBusy(true);
    setWoErr(null);
    try {
      const created = await api.createWorkOrderFromRecommendation();
      setWo(created);
      onWorkOrderCreated?.(created);
    } catch (e) {
      setWoErr(e.message);
    } finally {
      setWoBusy(false);
    }
  };

  const exportAudit = async () => {
    setAuditBusy(true);
    try {
      const rows = await api.getApprovalAudit();
      downloadFile(
        `twinforge-approval-audit-${new Date().toISOString().slice(0, 10)}.json`,
        JSON.stringify(rows, null, 2),
        'application/json',
      );
    } catch (e) {
      setWoErr(e.message);
    } finally {
      setAuditBusy(false);
    }
  };

  return (
    <section className="card tf-compact-card" aria-label="Decision rail" data-testid="recommendation-card">
      <h2>
        <span>Decision rail · Recommended action</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          {compMeta && (
            <span className={`badge ${aligned ? 'warning' : 'ok'}`} data-testid="rec-selected-comp">
              Focus: {compMeta.label}
            </span>
          )}
          <span className={`badge ${decision ? (decision.decision === 'reject' ? 'critical' : 'ok') : 'warning'}`} data-testid="approval-state-badge">
            {decision ? `${decision.decision.toUpperCase()}${decision.ts ? ` · ${formatTime(decision.ts)}` : ''}` : 'Pending Review'}
          </span>
          <span className={`pill ${r.urgency}`}><span className="dot" aria-hidden="true" />{r.urgency}</span>
        </div>
      </h2>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 4 }}>
        <div style={{ fontSize: 15, fontWeight: 600 }} data-testid="rec-action">{r.action}</div>
        {actByH !== null && r.urgency !== 'normal' && (
          <span className="badge warning mono" data-testid="act-by-countdown">
            {actByH <= 0 ? 'Act now (0h)' : `Act within ${formatDeadlineVal(actByH)} h`}
          </span>
        )}
      </div>

      {r.ai_action && r.ai_action !== r.action && (
        <div className="muted mono" style={{ fontSize: '0.74rem', marginBottom: 4 }} data-testid="rec-original-action">
          AI original: {r.ai_action} → Engineer override active
        </div>
      )}

      <div className="muted" style={{ marginBottom: 8, fontSize: '0.78rem' }} data-testid="optimizer-summary">
        Confidence {formatPercent(r.confidence)}
        {r.cost_if_ignored_usd ? ` · Cost if ignored $${r.cost_if_ignored_usd.toLocaleString()}` : ''}
        {showOptimalWindow
          ? ` · Optimal window: ${r.optimal_repair_at_h}h${r.expected_cost_usd != null ? ` ($${r.expected_cost_usd.toLocaleString()})` : ''}`
          : ''}
      </div>

      {topFactors.length > 0 && (
        <div style={{ display: 'grid', gap: 4, marginBottom: 8 }} data-testid="top-factor-bars">
          <div className="muted" style={{ fontSize: 11 }}>Top contributing factors</div>
          {topFactors.map((f) => {
            const pct = Math.min(100, Math.max(8, Math.round((Math.abs(Number(f.value || 0)) / maxFactor) * 100)));
            return (
              <div key={f.name} style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 6, alignItems: 'center', fontSize: '0.74rem' }}>
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span>{f.name}</span>
                    <span className="mono">{Number(f.value).toFixed(2)}{f.unit ? ` ${f.unit}` : ''}</span>
                  </div>
                  <div className="bar" style={{ marginBlockStart: 2 }}>
                    <span style={{ width: `${pct}%`, background: pct >= 70 ? 'var(--crit)' : 'var(--accent)' }} />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div style={{ marginBottom: 8 }}>
        <div className="muted" style={{ fontSize: 11, marginBottom: 2 }}>Why</div>
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: '0.78rem' }}>{r.explanation.slice(0, 3).map((e) => <li key={e}>{e}</li>)}</ul>
      </div>

      <ApprovalButtons onDecide={onDecide} disabled={pending} decision={decision} error={decideError} />

      <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px solid var(--border)', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
        {activeWo && (
          <div className="mono" style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 6 }} data-testid="work-order-created">
            <span className={`badge ${activeWo.status === 'done' || activeWo.status === 'completed' ? 'ok' : activeWo.status === 'scheduled' ? 'warning' : 'critical'}`}>
              WO #{activeWo.id}: {activeWo.status}
            </span>
            <span className="muted">
              {activeWo.component || 'pump'} · {activeWo.due_in_hours != null ? (activeWo.due_in_hours <= 0 ? 'due in 0h (act now)' : `due in ${formatDeadlineVal(activeWo.due_in_hours)}h`) : 'inspect (no deadline)'}
            </span>
          </div>
        )}
        {!activeWo && r.urgency !== 'normal' && (
          <button type="button" className="btn" disabled={woBusy} onClick={createWo}>
            {woBusy ? 'Creating work order…' : 'Dispatch Work Order'}
          </button>
        )}
        {onOpenQueue && (
          <button type="button" className="btn" onClick={onOpenQueue}>
            View Work Orders
          </button>
        )}
        <button type="button" className="btn" disabled={auditBusy} onClick={exportAudit} data-testid="export-audit-btn">
          {auditBusy ? 'Exporting…' : 'Export Audit'}
        </button>
        {woErr && <div className="alert critical" role="alert" style={{ marginTop: 6 }}>{woErr}</div>}
      </div>
    </section>
  );
}
