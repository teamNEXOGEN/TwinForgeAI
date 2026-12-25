import { useState } from 'react';
import { SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';
import { statusColor } from '../utils/colors.js';
import { formatNumber, formatPercent } from '../utils/format.js';

function computeEarlierDeltaHours(earliestTs, thresholdTs) {
  if (!earliestTs || !thresholdTs) return null;
  const eMs = Date.parse(String(earliestTs));
  const tMs = Date.parse(String(thresholdTs));
  if (!Number.isFinite(eMs) || !Number.isFinite(tMs)) return null;
  return Number(((tMs - eMs) / 3600000).toFixed(2));
}

/**
 * Interactive replay timeline supporting:
 * 1) Live twin session buffer (`history` prop)
 * 2) Historical failure reconstruction (`historicalReplay` + `scrubIndex`/`onSelectIndex`)
 */
export default function ReplayTimeline({
  history = [],
  historicalReplay = null,
  scrubIndex = null,
  onSelectIndex = null,
}) {
  const [selectedTick, setSelectedTick] = useState(null);

  if (historicalReplay && Array.isArray(historicalReplay.points) && historicalReplay.points.length > 0) {
    const pts = historicalReplay.points;
    const activeIdx =
      scrubIndex !== null && scrubIndex !== undefined
        ? Math.max(0, Math.min(pts.length - 1, scrubIndex))
        : pts.length - 1;
    const current = pts[activeIdx];
    const earliestIdx = pts.findIndex((p) => p.earliest_warning);
    const thresholdIdx = pts.findIndex((p) => p.first_threshold_alarm);
    const failureIdx = pts.findIndex((p) => p.failure_point);

    const earliestPt = earliestIdx >= 0 ? pts[earliestIdx] : null;
    const thresholdPt = thresholdIdx >= 0 ? pts[thresholdIdx] : null;
    const failurePt = failureIdx >= 0 ? pts[failureIdx] : null;

    const deltaH =
      historicalReplay.earlier_than_threshold_h ??
      computeEarlierDeltaHours(historicalReplay.earliest_warning_timestamp, historicalReplay.threshold_alarm_timestamp);

    const calloutText =
      historicalReplay.warned_earlier_callout ||
      (deltaH !== null
        ? deltaH > 0
          ? `warned ${deltaH} h earlier than the threshold alarm`
          : deltaH === 0
            ? 'warned at the same time as the threshold alarm'
            : `warned ${Math.abs(deltaH)} h after the threshold alarm`
        : historicalReplay.warning_lead_time_h != null
          ? `warned ${historicalReplay.warning_lead_time_h} h before functional failure (fixed threshold not yet breached)`
          : 'No early warning triggered before failure limit');

    const sig = current?.signals || {};

    return (
      <div className="card" data-testid="historical-replay-timeline">
        <h2>
          <span>Historical failure timeline · {historicalReplay.label}</span>
          <span className="muted mono" style={{ textTransform: 'none', letterSpacing: 0 }}>
            t = {current.hours_since_start}h · {current.timestamp}
          </span>
        </h2>

        <div className="banner-calm" style={{ marginBottom: 10, display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8 }} data-testid="early-warning-callout">
          <div>
            <strong>TwinForge vs Fixed-Threshold Alarm:</strong>{' '}
            <span data-testid="early-warning-callout-text">{calloutText}</span>
          </div>
          {historicalReplay.threshold_alarm_signal && (
            <span className="muted mono" style={{ fontSize: '0.78rem' }}>
              Fixed trigger: {historicalReplay.threshold_alarm_signal} = {historicalReplay.threshold_alarm_value} (limit {historicalReplay.threshold_alarm_limit})
            </span>
          )}
        </div>

        <div className="btn-row" style={{ marginBottom: 8 }} data-testid="timeline-milestones">
          {earliestPt && (
            <button
              type="button"
              className="btn"
              style={{ minBlockSize: 26, padding: '3px 9px', fontSize: '0.74rem', borderColor: '#22e5a8' }}
              onClick={() => onSelectIndex?.(earliestIdx)}
              data-testid="marker-earliest-warning"
            >
              Earliest Warning · {earliestPt.hours_since_start}h
            </button>
          )}
          {thresholdPt && (
            <button
              type="button"
              className="btn"
              style={{ minBlockSize: 26, padding: '3px 9px', fontSize: '0.74rem', borderColor: 'var(--warn)' }}
              onClick={() => onSelectIndex?.(thresholdIdx)}
              data-testid="marker-threshold-alarm"
            >
              Fixed-Threshold Alarm · {thresholdPt.hours_since_start}h
            </button>
          )}
          {failurePt && (
            <button
              type="button"
              className="btn"
              style={{ minBlockSize: 26, padding: '3px 9px', fontSize: '0.74rem', borderColor: 'var(--crit)' }}
              onClick={() => onSelectIndex?.(failureIdx)}
              data-testid="marker-failure-point"
            >
              Failure Limit (Truth) · {failurePt.hours_since_start}h
            </button>
          )}
        </div>

        <div style={{ display: 'flex', height: 28, gap: 1, alignItems: 'flex-end' }} data-testid="timeline" role="group" aria-label="Historical failure scrub timeline">
          {pts.map((p, idx) => {
            const isSelected = idx === activeIdx;
            const markerColor = p.earliest_warning
              ? '#22e5a8'
              : p.first_threshold_alarm
                ? '#f59e0b'
                : p.failure_point
                  ? '#ef4444'
                  : null;
            return (
              <button
                key={p.timestamp || idx}
                type="button"
                title={`t=${p.hours_since_start}h · health ${p.health}%${p.earliest_warning ? ' · EARLIEST WARNING' : ''}${p.first_threshold_alarm ? ' · FIXED THRESHOLD ALARM' : ''}${p.failure_point ? ' · FAILURE (TRUTH)' : ''}`}
                aria-label={`Hour ${p.hours_since_start}, health ${p.health} percent`}
                onClick={() => onSelectIndex?.(idx)}
                style={{
                  flex: 1,
                  minWidth: 2,
                  height: markerColor ? 28 : 22,
                  padding: 0,
                  border: isSelected ? '2px solid #edf3fa' : markerColor ? `2px solid ${markerColor}` : 'none',
                  background: statusColor(p.status),
                }}
              />
            );
          })}
        </div>

        <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
          Markers: <span style={{ color: '#22e5a8' }}>Earliest Twin Warning</span> ·{' '}
          <span style={{ color: '#f59e0b' }}>Fixed-Threshold Alarm</span> ·{' '}
          <span style={{ color: '#ef4444' }}>Ground-Truth Failure</span>. Click any bar or drag scrubber above.
        </div>

        <div className="residual-bar mono" style={{ marginTop: 8, marginBottom: 0, flexWrap: 'wrap' }} data-testid="replay-snapshot">
          <span>Hour: <strong>{current.hours_since_start}h</strong></span>
          <span>Component Health: <strong>{formatNumber(current.health, 1)}%</strong></span>
          <span>Index: {formatNumber(current.degradation_index, 3)}</span>
          <span>Vib: {formatNumber(sig.vibration, 2)} mm/s</span>
          <span>Bearing: {formatNumber(sig.bearing_temp, 1)} °C</span>
          <span>Motor: {formatNumber(sig.motor_temp, 1)} °C</span>
          <span>Truth Damage: <strong>{current.truth_damage != null ? `${formatNumber(current.truth_damage * 100, 1)}%` : '–'}</strong></span>
          <span>Truth RUL: <strong>{current.truth_rul_hours != null ? `${formatNumber(current.truth_rul_hours, 1)}h` : '–'}</strong></span>
        </div>
      </div>
    );
  }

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
