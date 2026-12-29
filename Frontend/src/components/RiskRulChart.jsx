import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import ConfidenceBand from './ConfidenceBand.jsx';

export default function RiskRulChart({
  history = [],
  rul,
  rulP25 = null,
  rulReason = null,
  rulDisplayMode = null,
  rulReliable = null,
  outOfEnvelopeScore = null,
  rulWideningFactor = null,
  rulRatePerH = null,
}) {
  const data = history.map((h) => ({
    t: h.tick,
    risk: typeof h.risk === 'number' && Number.isFinite(h.risk) ? h.risk : null,
  }));
  const effectiveReason = rulReason || (rul?.p50 == null ? 'no_trend' : null);
  return (
    <div className="card tf-compact-card">
      <h2>Failure risk &amp; remaining useful life</h2>
      <ResponsiveContainer width="100%" height={66}>
        <AreaChart data={data} margin={{ top: 4, right: 10, left: -22, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="t" stroke="#8a94a6" tick={{ fontSize: 10 }} />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 10 }} />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <Area type="monotone" dataKey="risk" stroke="#f0a02b" fill="#f0a02b33" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
      <div style={{ marginTop: 6 }}>
        <div className="muted" style={{ fontSize: '0.74rem', marginBottom: 3 }}>Remaining useful life (uncertainty band)</div>
        {rul
          ? (
            <ConfidenceBand
              {...rul}
              p25={rulP25}
              reason={effectiveReason}
              display_mode={rul.display_mode ?? rulDisplayMode}
              reliable={rul.reliable ?? rulReliable}
              out_of_envelope_score={rul.out_of_envelope_score ?? outOfEnvelopeScore}
              widening_factor={rul.widening_factor ?? rulWideningFactor}
              rate_per_h={rul.rate_per_h ?? rulRatePerH}
            />
          )
          : <ConfidenceBand p50={null} reason="no_trend" />}
      </div>
    </div>
  );
}
