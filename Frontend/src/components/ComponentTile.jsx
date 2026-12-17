import { formatPercent } from '../utils/format.js';
import { statusColor } from '../utils/colors.js';
import { STATUS_LABELS } from '../constants.js';

export default function ComponentTile({ component, selected = false, onSelect }) {
  const { id, name, health, status, risk } = component;
  const label = STATUS_LABELS[status] || status;
  const body = (
    <>
      <div className="row">
        <strong>{name}</strong>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span className={`badge ${status}`}>{label}</span>
          <span className="mono">{formatPercent(health)}</span>
        </span>
      </div>
      <div className="bar">
        <span style={{ width: `${Math.round(health * 100)}%`, background: statusColor(status) }} />
      </div>
      {risk !== undefined && (
        <div className="muted mono" style={{ fontSize: 11, marginTop: 4 }}>
          Risk {formatPercent(risk)}
        </div>
      )}
    </>
  );

  if (onSelect) {
    return (
      <button
        type="button"
        className={`tile ${status}${selected ? ' selected' : ''}`}
        data-testid={`tile-${id}`}
        aria-pressed={selected}
        onClick={() => onSelect(selected ? null : id)}
      >
        {body}
      </button>
    );
  }

  return (
    <div className={`tile ${status}`} data-testid={`tile-${id}`}>
      {body}
    </div>
  );
}
