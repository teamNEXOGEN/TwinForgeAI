import { formatPercent } from '../utils/format.js';
import { statusColor } from '../utils/colors.js';

export default function ComponentTile({ component }) {
  const { name, health, status } = component;
  return (
    <div className={`tile ${status}`} data-testid={`tile-${component.id}`}>
      <div className="row">
        <strong>{name}</strong>
        <span className="mono">{formatPercent(health)}</span>
      </div>
      <div className="bar">
        <span style={{ width: `${Math.round(health * 100)}%`, background: statusColor(status) }} />
      </div>
    </div>
  );
}
