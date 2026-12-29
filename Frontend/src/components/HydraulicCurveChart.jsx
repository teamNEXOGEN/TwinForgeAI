import { useMemo } from 'react';
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ASSET_META } from '../constants.js';
import { computePumpHydraulics } from '../utils/pumpMetrics.js';

/**
 * Centrifugal Pump Hydraulic H–Q Performance Curve:
 * - Affinity-scaled rated head curve H(Q) = H_shutoff - k * Q^2
 * - Best Efficiency Point (BEP) reference line at ~140 m³/h @ 42 m
 * - Live duty operating point (Flow m³/h, Total Dynamic Head m)
 */
export default function HydraulicCurveChart({ telemetry = {}, expected = {} }) {
  const rpm = Number(telemetry.speed_rpm ?? ASSET_META.ratedRpm);
  const speedRatio = Number.isFinite(rpm) && rpm > 0 ? rpm / ASSET_META.ratedRpm : 1.0;
  const hyd = computePumpHydraulics(telemetry, expected);

  const curveData = useMemo(() => {
    const qMax = 180;
    const h0 = 56 * speedRatio * speedRatio;
    const ratedH = ASSET_META.ratedHeadM * speedRatio * speedRatio;
    const k = (h0 - ratedH) / (ASSET_META.ratedFlowM3h ** 2);
    const pts = [];
    for (let q = 0; q <= qMax; q += 15) {
      pts.push({
        flow: q,
        ratedHead: +Math.max(0, h0 - k * q * q).toFixed(1),
      });
    }
    return pts;
  }, [speedRatio]);

  const liveFlow = Number.isFinite(Number(telemetry.flow_m3h)) ? +Number(telemetry.flow_m3h).toFixed(1) : null;
  const liveHead = hyd.headMeters;
  const livePoint = liveFlow !== null && liveHead !== null ? [{ flow: liveFlow, liveHead }] : [];
  const offCurve = hyd.flowDeviationPct !== null && Math.abs(hyd.flowDeviationPct) >= 8;

  return (
    <div className="card" data-testid="hydraulic-curve-card">
      <h2>
        <span>Hydraulic H–Q Duty Curve</span>
        <span className={`badge ${offCurve ? 'warning' : 'ok'}`}>
          {offCurve ? `Off-curve (${hyd.flowDeviationPct > 0 ? '+' : ''}${hyd.flowDeviationPct}%)` : 'On Affinity Curve'}
        </span>
      </h2>
      <div className="residual-bar mono" style={{ marginBottom: 8 }}>
        <span>Q: {liveFlow ?? '–'} m³/h</span>
        <span>H: {liveHead ?? '–'} m</span>
        <span>BEP: {ASSET_META.ratedFlowM3h} m³/h @ {ASSET_META.ratedHeadM} m</span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <ComposedChart data={curveData} margin={{ top: 8, right: 14, left: -12, bottom: 4 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis
            dataKey="flow"
            type="number"
            domain={[0, 180]}
            stroke="#8a94a6"
            tick={{ fontSize: 11 }}
            unit=" m³/h"
          />
          <YAxis domain={[0, 75]} stroke="#8a94a6" tick={{ fontSize: 11 }} unit=" m" />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <ReferenceLine
            x={ASSET_META.ratedFlowM3h}
            stroke="#22e5a8"
            strokeDasharray="4 4"
            label={{ value: 'BEP', fill: '#22e5a8', fontSize: 10, position: 'insideTopRight' }}
          />
          <Line
            type="monotone"
            dataKey="ratedHead"
            name="Affinity curve"
            stroke="#38bdf8"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
          <ReferenceDot
            x={ASSET_META.ratedFlowM3h}
            y={+(ASSET_META.ratedHeadM * speedRatio * speedRatio).toFixed(1)}
            r={4}
            fill="#22e5a8"
            stroke="#041224"
          />
          {livePoint.length > 0 && (
            <Scatter
              data={livePoint}
              dataKey="liveHead"
              name="Live duty point"
              fill={offCurve ? '#fb7185' : '#fbbf24'}
              isAnimationActive={false}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
