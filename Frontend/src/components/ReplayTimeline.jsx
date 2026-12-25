import { useState } from 'react';
import { SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';
import { statusColor } from '../utils/colors.js';
import { formatNumber, formatPercent } from '../utils/format.js';

/** Interactive strip of recent twin states coloured by status; click a tick to inspect telemetry. */
export default function ReplayTimeline({ history = [] }) {
  const [selectedTick, setSelectedTick] = useState(null);
  const inspected = history.find((h) => h.tick === selectedTick) || history[history.length - 1] || null;
  const anomalyOnset = history.find((h) => h.anomaly_score >= 0.35 || h.status !== 'normal');
  const firstWarning = history.find((h) => h.status !== 'normal');
  const failurePoint = history.find((h) => h.status === 'critical' || h.pump_state === 'tripped');
  const repairPoint = [...history].reverse().find((h) => Boolean(h.repair_event));
  const riskVals = history.map((h) => h.risk).filter((v) => typeof v === 'number' && Number.isFinite(v));
  const healthVals = history.map((h) => h.health_score).filter((v) => typeof v === 'number' && Number.isFinite(v));
  const peakRisk = riskVals.length ? Math.max(...riskVals) : null;
  const minHealth = healthVals.length ? Math.min(...healthVals) : null;

  return (
    <div className="card">
      <h2>
        <span>Session timeline</span>
        <span className="muted mono" style={{ textTransform: 'none', letterSpacing: 0 }}>
          {firstWarning ? `First warning at t=${firstWarning.tick}` : 'Zero warnings in buffer'} · Peak risk {formatPercent(peakRisk)} · Min health {formatPercent(minHealth)}
        </span>
      </h2>
      <div className="btn-row" style={{ marginBottom: 8 }} data-testid="timeline-milestones">
        {anomalyOnset && (
          <button type="button" className="btn" style={{ minBlockSize: 24, padding: '2px 8px', fontSize: '0.72rem' }} onClick={() => setSelectedTick(anomalyOnset.tick)}>
            Anomaly Onset · t={anomalyOnset.tick}
          </button>
        )}
        {firstWarning && (
          <button type="button" className="btn" style={{ minBlockSize: 24, padding: '2px 8px', fontSize: '0.72rem', borderColor: 'var(--warn)' }} onClick={() => setSelectedTick(firstWarning.tick)}>
            Warning Issued · t={firstWarning.tick}
          </button>
        )}
        {failurePoint && (
          <button type="button" className="btn" style={{ minBlockSize: 24, padding: '2px 8px', fontSize: '0.72rem', borderColor: 'var(--crit)' }} onClick={() => setSelectedTick(failurePoint.tick)}>
            {failurePoint.pump_state === 'tripped' ? 'Trip Point' : 'Critical Point'} · t={failurePoint.tick}
          </button>
        )}
        {repairPoint && (
          <button type="button" className="btn" style={{ minBlockSize: 24, padding: '2px 8px', fontSize: '0.72rem', borderColor: 'var(--ok)' }} onClick={() => setSelectedTick(repairPoint.tick)} data-testid="timeline-repair-milestone">
            Repair Executed · t={repairPoint.tick}
          </button>
        )}
      </div>
      <div style={{ display: 'flex', height: 24, gap: 1 }} data-testid="timeline" role="group" aria-label="Replay tick timeline">
        {history.map((h) => {
          const isMilestone =
            h.tick === anomalyOnset?.tick || h.tick === firstWarning?.tick || h.tick === failurePoint?.tick;
          return (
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
                border: inspected?.tick === h.tick ? '2px solid #edf3fa' : isMilestone ? '1px solid #38bdf8' : 'none',
                background: statusColor(h.status),
              }}
            />
          );
        })}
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
