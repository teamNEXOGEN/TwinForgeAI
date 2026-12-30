import { useEffect, useState } from 'react';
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
import { formatNumber, historyElapsedHours } from '../utils/format.js';
import { signalResidual } from '../utils/pumpMetrics.js';
import { COMPONENT_META_V2, SIGNAL_META_BY_ID } from '../utils/v2Adapter.js';

/** Actual vs load-conditioned expected value: the visual proof that thresholds are not fixed. */
// Keep a minimum visible span (20% of the mean) so sensor noise is not blown up on the axis.
function paddedDomain([min, max]) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return ['auto', 'auto'];
  const mid = (min + max) / 2;
  const span = Math.max(max - min, Math.abs(mid) * 0.2, 0.1);
  return [Math.floor((mid - span * 0.6) * 10) / 10, Math.ceil((mid + span * 0.6) * 10) / 10];
}

function zHeatBg(z) {
  if (typeof z !== 'number' || !Number.isFinite(z)) return 'transparent';
  const az = Math.abs(z);
  if (az >= 3.0) return `rgba(251, 113, 133, ${Math.min(0.32, 0.14 + (az - 3) * 0.04).toFixed(2)})`;
  if (az >= 2.0) return 'rgba(251, 191, 36, 0.16)';
  if (az >= 1.2) return 'rgba(56, 189, 248, 0.09)';
  return 'transparent';
}

export default function TelemetryChart({
  history = [],
  quality = {},
  qualityExtra = {},
  signalsV2 = [],
  selectedComponent = null,
}) {
  const [signal, setSignal] = useState('vibration_mm_s');

  useEffect(() => {
    if (!selectedComponent) return;
    const compMeta = COMPONENT_META_V2[selectedComponent];
    const sigMeta = compMeta ? SIGNAL_META_BY_ID[compMeta.primarySignal] : null;
    if (sigMeta?.v1Key) {
      setSignal(sigMeta.v1Key);
    }
  }, [selectedComponent]);

  const meta = SIGNALS.find((s) => s.key === signal) || SIGNALS[0];
  const mergedQuality = { ...quality, ...qualityExtra };

  const getExpected = (h) => h?.expected?.[signal] ?? h?.expected_extra?.[signal];
  const elapsedHours = historyElapsedHours(history);
  const data = history.map((h, idx) => {
    const a = h.telemetry?.[signal];
    const e = getExpected(h);
    return {
      t_h: elapsedHours[idx],
      actual: typeof a === 'number' && Number.isFinite(a) ? a : null,
      expected: typeof e === 'number' && Number.isFinite(e) ? e : null,
    };
  });
  const hasChartSeries = data.some((d) => d.actual !== null || d.expected !== null);
  const latest = history[history.length - 1];
  const latestExpectedMap = { ...(latest?.expected || {}), ...(latest?.expected_extra || {}) };
  const res = signalResidual(latest?.telemetry, latestExpectedMap, signal);

  const isVib = signal === 'vibration_mm_s';
  const vibCriterionII = isVib && res.delta !== null ? res.delta : null;
  const activeCompSignals = new Set(COMPONENT_META_V2[selectedComponent]?.signals || []);

  return (
    <div className="card tf-compact-card">
      <h2>
        <span>Telemetry ({meta.label}) &amp; {signalsV2.length || SIGNALS.length}-signal heatmap</span>
        <SensorQualityBadge quality={mergedQuality[signal] || 'ok'} />
      </h2>
      {signalsV2.length === 0 && <SignalSelector selected={signal} onChange={setSignal} />}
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
      {hasChartSeries ? (
        <ResponsiveContainer width="100%" height={signalsV2.length ? 92 : 210}>
          <LineChart data={data} margin={{ top: 4, right: 12, left: -10, bottom: 16 }}>
            <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
            <XAxis
              dataKey="t_h"
              type="number"
              domain={['dataMin', 'dataMax']}
              stroke="#8a94a6"
              tick={{ fontSize: 10 }}
              tickFormatter={(v) => `${Number(v).toFixed(1)} h`}
              label={{ value: 'Elapsed Twin Time (h)', position: 'insideBottom', offset: -10, fill: '#8a94a6', fontSize: 10 }}
            />
            <YAxis stroke="#8a94a6" tick={{ fontSize: 10 }} domain={paddedDomain} unit={` ${meta.unit}`} width={68} />
            <Tooltip
              contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
              labelFormatter={(v) => `Elapsed time: ${Number(v).toFixed(2)} h`}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {isVib && (
              <ReferenceLine y={1.4} stroke="#22e5a8" strokeDasharray="2 4" label={{ value: 'Zone A/B 1.4', fill: '#22e5a8', fontSize: 9, position: 'insideTopLeft' }} />
            )}
            {isVib && (
              <ReferenceLine y={2.8} stroke="#fbbf24" strokeDasharray="3 3" label={{ value: 'Zone B/C 2.8', fill: '#fbbf24', fontSize: 9, position: 'insideTopLeft' }} />
            )}
            {isVib && (
              <ReferenceLine y={4.5} stroke="#fb7185" strokeDasharray="4 3" label={{ value: 'Zone C/D 4.5', fill: '#fb7185', fontSize: 9, position: 'insideTopLeft' }} />
            )}
            <Line type="monotone" dataKey="actual" name="Actual" stroke="#38bdf8" dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line type="monotone" dataKey="expected" name="Expected (load-aware)" stroke="#8a94a6" strokeDasharray="5 4" dot={false} strokeWidth={1.75} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <div
          className="muted"
          style={{
            height: signalsV2.length ? 92 : 210,
            display: 'grid',
            placeItems: 'center',
            fontSize: '0.78rem',
            border: '1px dashed var(--border)',
            borderRadius: 6,
          }}
          data-testid="telemetry-no-samples"
        >
          No numeric samples yet for {meta.label}
        </div>
      )}

      {signalsV2.length > 0 && (
        <div className="signals-heatmap-wrap">
          <table className="signals-heatmap-table mono" data-testid="signals-table">
            <thead>
              <tr>
                <th>Signal</th>
                <th>Meas</th>
                <th>Exp</th>
                <th>Res</th>
                <th>z</th>
                <th>Qual</th>
              </tr>
            </thead>
            <tbody>
              {signalsV2.map((s) => {
                const isSelectedSig = s.v1Key === signal;
                const isCompSig = activeCompSignals.has(s.id);
                const zVal = typeof s.z === 'number' && Number.isFinite(s.z) ? s.z : null;
                return (
                  <tr
                    key={s.id}
                    data-testid={`signal-row-${s.id}`}
                    data-active-comp={isCompSig ? 'true' : 'false'}
                    data-selected={isSelectedSig ? 'true' : 'false'}
                    style={{
                      background: zHeatBg(zVal),
                      outline: isSelectedSig ? '1px solid #38bdf8' : undefined,
                      cursor: s.v1Key ? 'pointer' : 'default',
                    }}
                    onClick={() => s.v1Key && setSignal(s.v1Key)}
                  >
                    <td style={{ fontFamily: 'var(--sans)', fontWeight: isCompSig ? 700 : 500 }}>
                      {isCompSig ? '▸ ' : ''}{s.label}
                    </td>
                    <td>{s.measured != null ? formatNumber(s.measured, 2) : '–'}</td>
                    <td className="muted">{s.expected != null ? formatNumber(s.expected, 2) : '–'}</td>
                    <td>{s.residual != null ? `${s.residual >= 0 ? '+' : ''}${formatNumber(s.residual, 2)}` : '–'}</td>
                    <td style={{ color: zVal != null && Math.abs(zVal) >= 3 ? 'var(--crit)' : zVal != null && Math.abs(zVal) >= 2 ? 'var(--warn)' : 'var(--text)' }}>
                      {zVal != null ? formatNumber(zVal, 2) : '–'}
                    </td>
                    <td>
                      <span className={`badge ${s.quality === 'ok' ? 'ok' : s.quality === 'drift' || s.quality === 'stuck' || s.quality === 'missing' || s.quality === 'out_of_range' ? 'critical' : 'warning'}`}>
                        {s.quality}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
