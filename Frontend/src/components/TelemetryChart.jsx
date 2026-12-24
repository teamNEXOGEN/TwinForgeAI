import { useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import SignalSelector from './SignalSelector.jsx';
import SensorQualityBadge from './SensorQualityBadge.jsx';
import { SIGNALS } from '../constants.js';
import { formatNumber } from '../utils/format.js';
import { signalResidual } from '../utils/pumpMetrics.js';

/** Actual vs load-conditioned expected value: the visual proof that thresholds are not fixed. */
// Keep a minimum visible span (20% of the mean) so sensor noise is not blown up on the axis.
function paddedDomain([min, max]) {
  const mid = (min + max) / 2;
  const span = Math.max(max - min, Math.abs(mid) * 0.2, 0.1);
  return [Math.floor((mid - span * 0.6) * 10) / 10, Math.ceil((mid + span * 0.6) * 10) / 10];
}

export default function TelemetryChart({ history = [], quality = {}, qualityExtra = {} }) {
  const [signal, setSignal] = useState('vibration_mm_s');
  const meta = SIGNALS.find((s) => s.key === signal) || SIGNALS[0];
  const mergedQuality = { ...quality, ...qualityExtra };

  const getExpected = (h) => h?.expected?.[signal] ?? h?.expected_extra?.[signal];
  const data = history.map((h) => ({ t: h.tick, actual: h.telemetry?.[signal], expected: getExpected(h) }));
  const latest = history[history.length - 1];
  const latestExpectedMap = { ...(latest?.expected || {}), ...(latest?.expected_extra || {}) };
  const res = signalResidual(latest?.telemetry, latestExpectedMap, signal);

  const isVib = signal === 'vibration_mm_s';
  const vibCriterionII = isVib && res.delta !== null ? res.delta : null;

  return (
    <div className="card">
      <h2>
        <span>Telemetry: actual vs expected</span>
        <SensorQualityBadge quality={mergedQuality[signal] || 'ok'} />
      </h2>
      <SignalSelector selected={signal} onChange={setSignal} />
      {res.actual !== null && (
        <div className="residual-bar mono" data-testid="telemetry-residual">
          <span>Actual: <strong>{formatNumber(res.actual, 2)} {meta.unit}</strong></span>
          {res.expected !== null && <span>Expected: {formatNumber(res.expected, 2)} {meta.unit}</span>}
          {res.delta !== null && (
            <span style={{ color: res.pct != null && Math.abs(res.pct) > 15 ? 'var(--warn)' : 'var(--ok)' }}>
              {isVib ? 'ISO Criterion II Δ: ' : 'Residual Δ: '}
              {res.delta >= 0 ? '+' : ''}{formatNumber(res.delta, 2)} ({res.pct >= 0 ? '+' : ''}{formatNumber(res.pct, 1)}%)
            </span>
          )}
          {vibCriterionII !== null && (
            <span className="muted">
              ISO 20816-3: {res.actual >= 4.5 ? 'Zone D (Damage)' : res.actual >= 2.8 ? 'Zone C (Unsat.)' : res.actual >= 1.4 ? 'Zone B (Satisfactory)' : 'Zone A (Good)'}
            </span>
          )}
        </div>
      )}
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data} margin={{ top: 5, right: 12, left: -8, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="t" stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <YAxis stroke="#8a94a6" tick={{ fontSize: 11 }} domain={paddedDomain} unit={` ${meta.unit}`} width={74} />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <Legend />
          {isVib && (
            <ReferenceLine y={1.4} stroke="#22e5a8" strokeDasharray="2 4" label={{ value: 'Zone A/B 1.4', fill: '#22e5a8', fontSize: 10, position: 'insideTopLeft' }} />
          )}
          {isVib && (
            <ReferenceLine y={2.8} stroke="#fbbf24" strokeDasharray="3 3" label={{ value: 'Zone B/C 2.8', fill: '#fbbf24', fontSize: 10, position: 'insideTopLeft' }} />
          )}
          {isVib && (
            <ReferenceLine y={4.5} stroke="#fb7185" strokeDasharray="4 3" label={{ value: 'Zone C/D 4.5', fill: '#fb7185', fontSize: 10, position: 'insideTopLeft' }} />
          )}
          <Line type="monotone" dataKey="actual" name="Actual" stroke="#38bdf8" dot={false} strokeWidth={2} isAnimationActive={false} />
          <Line type="monotone" dataKey="expected" name="Expected (load-aware)" stroke="#8a94a6" strokeDasharray="5 4" dot={false} strokeWidth={1.75} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
