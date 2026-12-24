import { useState } from 'react';
import ApprovalButtons from './ApprovalButtons.jsx';
import { api } from '../api.js';
import { formatPercent, formatTime } from '../utils/format.js';
import { COMPONENT_META_V2 } from '../utils/v2Adapter.js';

export default function RecommendationCard({
  recommendation,
  onDecide,
  pending,
  decision,
  onOpenQueue,
  onWorkOrderCreated,
  selectedComponent = null,
}) {
  const [wo, setWo] = useState(null);
  const [woBusy, setWoBusy] = useState(false);
  const [woErr, setWoErr] = useState(null);

  if (!recommendation) {
    return (
      <div className="card tf-compact-card">
        <h2>Recommendation</h2>
        <div className="muted">Waiting for recommendation…</div>
      </div>
    );
  }
  const r = recommendation;
  const compMeta = selectedComponent ? COMPONENT_META_V2[selectedComponent] : null;
  const targetComp = r.component || null;
  const aligned = Boolean(selectedComponent && targetComp && selectedComponent === targetComp);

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

  return (
    <div className="card tf-compact-card" data-testid="recommendation-card">
      <h2>
        <span>Recommended action</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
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
      <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 4 }} data-testid="rec-action">{r.action}</div>
      <div className="muted" style={{ marginBottom: 6, fontSize: '0.78rem' }}>
        Confidence {formatPercent(r.confidence)}
        {r.cost_if_ignored_usd ? ` · Cost if ignored $${r.cost_if_ignored_usd.toLocaleString()}` : ''}
        {r.optimal_repair_at_h !== null && r.optimal_repair_at_h !== undefined && r.urgency !== 'normal'
          ? ` · Optimal window: ${r.optimal_repair_at_h}h${r.expected_cost_usd != null ? ` ($${r.expected_cost_usd.toLocaleString()})` : ''}`
          : ''}
      </div>
      <div style={{ marginBottom: 8 }}>
        <div className="muted" style={{ fontSize: 11, marginBottom: 2 }}>Why</div>
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: '0.78rem' }}>{r.explanation.slice(0, 3).map((e) => <li key={e}>{e}</li>)}</ul>
      </div>
      <ApprovalButtons onDecide={onDecide} disabled={pending} decision={decision} />
      {r.urgency !== 'normal' && (
        <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px solid var(--border)', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
          {!wo ? (
            <button type="button" className="btn" disabled={woBusy} onClick={createWo}>
              {woBusy ? 'Creating work order…' : 'Dispatch Work Order'}
            </button>
          ) : (
            <div className="muted mono" style={{ fontSize: 12 }} data-testid="work-order-created">
              Work order #{wo.id} dispatched ({wo.priority}) · due in {wo.due_in_hours} h
            </div>
          )}
          {onOpenQueue && (
            <button type="button" className="btn" onClick={onOpenQueue}>
              View Work Orders
            </button>
          )}
          {woErr && <div className="alert critical" style={{ marginTop: 6 }}>{woErr}</div>}
        </div>
      )}
    </div>
  );
}
