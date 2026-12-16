import { SCENARIO_LABELS } from '../constants.js';
import { statusColor } from '../utils/colors.js';

/** Strip of recent twin states coloured by status, with scenario changes marked. */
export default function ReplayTimeline({ history = [] }) {
  return (
    <div className="card">
      <h2>Session timeline</h2>
      <div style={{ display: 'flex', height: 22, gap: 1 }} data-testid="timeline">
        {history.map((h) => (
          <div key={h.tick} title={`t=${h.tick} ${SCENARIO_LABELS[h.scenario] || h.scenario} · risk ${h.risk}`} style={{ flex: 1, background: statusColor(h.status) }} />
        ))}
      </div>
      <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>Green = healthy · amber = warning · red = critical. Last {history.length} ticks.</div>
    </div>
  );
}
