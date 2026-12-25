import { useId, useRef, useState } from 'react';
import { formatPercent } from '../utils/format.js';

export const REVIEW_ACTIONS = [
  { value: 'SCHEDULE_REPAIR', label: 'SCHEDULE_REPAIR (Schedule repair)' },
  { value: 'REDUCE_LOAD_AND_REPAIR_NOW', label: 'REDUCE_LOAD_AND_REPAIR_NOW (Immediate repair)' },
  { value: 'INSPECT', label: 'INSPECT (Field inspection)' },
  { value: 'CHECK_SENSORS', label: 'CHECK_SENSORS (Verify instrumentation)' },
  { value: 'CONTINUE_OPERATION', label: 'CONTINUE_OPERATION (Continue & monitor)' },
];

export default function ApprovalButtons({ onDecide, disabled = false, decision = null, error = null }) {
  const [note, setNote] = useState('');
  const [user, setUser] = useState('shift_engineer');
  const [newAction, setNewAction] = useState('INSPECT');
  const [validationErr, setValidationErr] = useState(null);
  const noteRef = useRef(null);
  const uid = useId();

  if (decision) {
    return (
      <div className="muted" style={{ display: 'grid', gap: 4, fontSize: '0.8rem' }} data-testid="approval-result">
        <div>
          Engineer decision: <strong>{decision.decision}</strong>
          {decision.user ? <span> by <strong>{decision.user}</strong></span> : null}
          {decision.reason || decision.note ? <span> — “{decision.reason || decision.note}”</span> : null}
        </div>
        {(decision.before_action || decision.after_action) && (
          <div className="mono" style={{ fontSize: '0.74rem' }}>
            Action: {decision.before_action || '–'} → <strong>{decision.after_action || decision.before_action}</strong>
            {decision.before_health != null && (
              <span>
                {' '}· Health: {formatPercent(decision.before_health)}
                {decision.after_health != null ? ` → ${formatPercent(decision.after_health)}` : ' (repair scheduled)'}
              </span>
            )}
          </div>
        )}
      </div>
    );
  }

  const send = (choice) => {
    const clean = note.trim();
    if ((choice === 'reject' || choice === 'modify') && !clean) {
      setValidationErr(`A rationale reason is required to ${choice} this recommendation.`);
      noteRef.current?.focus();
      return;
    }
    setValidationErr(null);
    if (choice === 'modify') {
      onDecide('modify', clean, { user: user.trim() || 'shift_engineer', reason: clean, new_action: newAction });
      return;
    }
    if (choice === 'reject') {
      onDecide('reject', clean, { user: user.trim() || 'shift_engineer', reason: clean });
      return;
    }
    if (clean) {
      const reviewer = user.trim();
      if (reviewer && reviewer !== 'shift_engineer') {
        onDecide('approve', clean, { user: reviewer, reason: clean });
      } else {
        onDecide('approve', clean);
      }
    } else {
      onDecide('approve');
    }
  };

  const noteId = `${uid}-reason`;
  const userId = `${uid}-user`;
  const actionId = `${uid}-action`;
  const displayedErr = validationErr || error?.message || null;

  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <div className="grid cols-2" style={{ gap: 8 }}>
        <label htmlFor={userId} className="muted" style={{ display: 'grid', gap: 2, fontSize: '0.74rem' }}>
          <span>Reviewer</span>
          <input
            id={userId}
            type="text"
            className="input-text"
            aria-label="Reviewer identifier"
            value={user}
            disabled={disabled}
            onChange={(e) => setUser(e.target.value)}
          />
        </label>

        <label htmlFor={actionId} className="muted" style={{ display: 'grid', gap: 2, fontSize: '0.74rem' }}>
          <span>Modify action picker</span>
          <select
            id={actionId}
            className="input-text"
            aria-label="Override action"
            value={newAction}
            disabled={disabled}
            onChange={(e) => setNewAction(e.target.value)}
          >
            {REVIEW_ACTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </label>
      </div>

      <label htmlFor={noteId} style={{ display: 'grid', gap: 2 }}>
        <span className="muted" style={{ fontSize: '0.74rem' }}>Engineer reason (optional for Approve, mandatory for Reject / Modify)</span>
        <input
          id={noteId}
          ref={noteRef}
          type="text"
          className="input-text"
          aria-label="Engineer rationale note"
          aria-invalid={displayedErr ? 'true' : undefined}
          placeholder="Reason / work-order note (mandatory for Reject or Modify)"
          value={note}
          disabled={disabled}
          onChange={(e) => {
            setNote(e.target.value);
            if (validationErr && e.target.value.trim()) setValidationErr(null);
          }}
        />
      </label>

      {displayedErr && (
        <div className="alert critical" role="alert" style={{ margin: 0, fontSize: '0.78rem' }} data-testid="approval-validation-error">
          {displayedErr}
        </div>
      )}

      <div className="btn-row">
        <button type="button" className="btn ok" disabled={disabled} onClick={() => send('approve')}>Approve</button>
        <button type="button" className="btn" disabled={disabled} onClick={() => send('modify')}>Modify</button>
        <button type="button" className="btn danger" disabled={disabled} onClick={() => send('reject')}>Reject</button>
      </div>
    </div>
  );
}
