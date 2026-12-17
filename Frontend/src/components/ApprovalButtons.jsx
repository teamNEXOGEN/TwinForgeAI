export default function ApprovalButtons({ onDecide, disabled, decision }) {
  if (decision) {
    return <div className="muted" data-testid="approval-result">Engineer decision: <strong>{decision.decision}</strong></div>;
  }
  return (
    <div className="btn-row">
      <button className="btn ok" disabled={disabled} onClick={() => onDecide('approve')}>Approve</button>
      <button className="btn" disabled={disabled} onClick={() => onDecide('modify')}>Modify</button>
      <button className="btn danger" disabled={disabled} onClick={() => onDecide('reject')}>Reject</button>
    </div>
  );
}
