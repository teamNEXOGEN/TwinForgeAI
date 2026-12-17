import ApprovalButtons from './ApprovalButtons.jsx';
import { formatPercent } from '../utils/format.js';

export default function RecommendationCard({ recommendation, onDecide, pending, decision }) {
  if (!recommendation) return <div className="card"><h2>Recommendation</h2><div className="muted">Waiting for recommendation…</div></div>;
  const r = recommendation;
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
    </div>
  );
}
