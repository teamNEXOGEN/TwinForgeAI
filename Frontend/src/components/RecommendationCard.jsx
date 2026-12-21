import { useState } from 'react';
import ApprovalButtons from './ApprovalButtons.jsx';
import { api } from '../api.js';
import { formatPercent } from '../utils/format.js';

export default function RecommendationCard({ recommendation, onDecide, pending, decision }) {
  const [wo, setWo] = useState(null);
  const [woBusy, setWoBusy] = useState(false);
  const [woErr, setWoErr] = useState(null);

  if (!recommendation) return <div className="card"><h2>Recommendation</h2><div className="muted">Waiting for recommendation…</div></div>;
  const r = recommendation;

  const createWo = async () => {
    setWoBusy(true);
    setWoErr(null);
    try {
      const created = await api.createWorkOrderFromRecommendation();
      setWo(created);
    } catch (e) {
      setWoErr(e.message);
    } finally {
      setWoBusy(false);
    }
  };

  return (
    <div className="card">
      <h2>
        <span>Recommended action</span>
        <span className={`pill ${r.urgency}`}><span className="dot" aria-hidden="true" />{r.urgency}</span>
      </h2>
      <div style={{ fontSize: 17, fontWeight: 600, marginBottom: 6 }} data-testid="rec-action">{r.action}</div>
      <div className="muted" style={{ marginBottom: 8 }}>
        Confidence {formatPercent(r.confidence)}
        {r.cost_if_ignored_usd ? ` · Cost if ignored $${r.cost_if_ignored_usd.toLocaleString()}` : ''}
      </div>
      <div style={{ marginBottom: 10 }}>
        <div className="muted" style={{ fontSize: 12, marginBottom: 2 }}>Why</div>
        <ul style={{ margin: 0, paddingLeft: 18 }}>{r.explanation.map((e) => <li key={e}>{e}</li>)}</ul>
      </div>
      <ApprovalButtons onDecide={onDecide} disabled={pending} decision={decision} />
      {r.urgency !== 'normal' && (
        <div style={{ marginTop: 10, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
          {!wo ? (
            <button type="button" className="btn" disabled={woBusy} onClick={createWo}>
              {woBusy ? 'Creating work order…' : 'Dispatch Work Order'}
            </button>
          ) : (
            <div className="muted mono" style={{ fontSize: 12 }} data-testid="work-order-created">
              Work order #{wo.id} dispatched ({wo.priority}) · due in {wo.due_in_hours} h
            </div>
          )}
          {woErr && <div className="alert critical" style={{ marginTop: 6 }}>{woErr}</div>}
        </div>
      )}
    </div>
  );
}
