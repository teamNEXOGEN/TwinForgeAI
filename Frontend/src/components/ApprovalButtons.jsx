import { useState } from 'react';

export default function ApprovalButtons({ onDecide, disabled, decision }) {
  const [note, setNote] = useState('');
  if (decision) {
    return (
      <div className="muted" data-testid="approval-result">
        Engineer decision: <strong>{decision.decision}</strong>
        {decision.note ? <span> — “{decision.note}”</span> : null}
      </div>
    );
  }
  const send = (choice) => {
    const clean = note.trim();
    if (clean) onDecide(choice, clean);
    else onDecide(choice);
  };
  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <input
        type="text"
        className="input-text"
        aria-label="Engineer rationale note"
        placeholder="Optional work-order note (e.g. schedule lube check)"
        value={note}
        disabled={disabled}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="btn-row">
        <button type="button" className="btn ok" disabled={disabled} onClick={() => send('approve')}>Approve</button>
        <button type="button" className="btn" disabled={disabled} onClick={() => send('modify')}>Modify</button>
        <button type="button" className="btn danger" disabled={disabled} onClick={() => send('reject')}>Reject</button>
      </div>
    </div>
  );
}
