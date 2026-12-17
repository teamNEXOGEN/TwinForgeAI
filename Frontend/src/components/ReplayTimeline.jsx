import { useState } from 'react';
import { SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';
import { statusColor } from '../utils/colors.js';
import { formatNumber, formatPercent } from '../utils/format.js';

/** Interactive strip of recent twin states coloured by status; click a tick to inspect telemetry. */
export default function ReplayTimeline({ history = [] }) {
  const [selectedTick, setSelectedTick] = useState(null);
  const inspected = history.find((h) => h.tick === selectedTick) || history[history.length - 1] || null;
  const firstWarning = history.find((h) => h.status !== 'normal');
  const peakRisk = history.length ? Math.max(...history.map((h) => h.risk || 0)) : 0;
  const minHealth = history.length ? Math.min(...history.map((h) => h.health_score ?? 1)) : 1;

  return (
    <div className="card">
      <h2>
        <span>Session timeline</span>
        <span className="muted mono" style={{ textTransform: 'none', letterSpacing: 0 }}>
          {firstWarning ? `First warning at t=${firstWarning.tick}` : 'Zero warnings in buffer'} · Peak risk {formatPercent(peakRisk)} · Min health {formatPercent(minHealth)}
        </span>
      </h2>
      <div style={{ display: 'flex', height: 24, gap: 1 }} data-testid="timeline" role="group" aria-label="Replay tick timeline">
        {history.map((h) => (
          <button
            key={h.tick}
            type="button"
            title={`t=${h.tick} ${SCENARIO_LABELS[h.scenario] || h.scenario} · risk ${h.risk}`}
            aria-label={`Tick ${h.tick}, ${STATUS_LABELS[h.status] || h.status}`}
            onClick={() => setSelectedTick(h.tick)}
            style={{
              flex: 1,
              minWidth: 2,
              padding: 0,
              border: inspected?.tick === h.tick ? '1px solid #edf3fa' : 'none',
              background: statusColor(h.status),
            }}
          />
        ))}
      </div>
      <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
        Green = healthy · amber = warning · red = critical. Last {history.length} ticks (click any bar to inspect snapshot).
      </div>

      {inspected && (
        <div className="residual-bar mono" style={{ marginTop: 8, marginBottom: 0 }} data-testid="replay-snapshot">
          <span>Tick: <strong>t={inspected.tick}</strong></span>
          <span>Scenario: {SCENARIO_LABELS[inspected.scenario] || inspected.scenario}</span>
          <span>Health: {formatPercent(inspected.health_score)}</span>
          <span>Risk: {formatPercent(inspected.risk)}</span>
          <span>Vib: {formatNumber(inspected.telemetry?.vibration_mm_s, 2)} mm/s</span>
          <span>Flow: {formatNumber(inspected.telemetry?.flow_m3h, 1)} m³/h</span>
        </div>
      )}
    </div>
  );
}
