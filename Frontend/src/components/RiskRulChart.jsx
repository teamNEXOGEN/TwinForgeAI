import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import ConfidenceBand from './ConfidenceBand.jsx';

export default function RiskRulChart({ history = [], rul, rulP25 = null, rulReason = null }) {
  const data = history.map((h) => ({ t: h.tick, risk: h.risk }));
  const effectiveReason = rulReason || (rul?.p50 == null ? 'no_trend' : null);
  return (
    <div className="card">
      <h2>Failure risk &amp; remaining useful life</h2>
      <ResponsiveContainer width="100%" height={160}>
        <AreaChart data={data} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="t" stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <Area type="monotone" dataKey="risk" stroke="#f0a02b" fill="#f0a02b33" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
      <div style={{ marginTop: 10 }}>
        <div className="muted" style={{ marginBottom: 4 }}>Remaining useful life (uncertainty band)</div>
        {rul
          ? <ConfidenceBand {...rul} p25={rulP25} reason={effectiveReason} />
          : <ConfidenceBand p50={null} reason="no_trend" />}
      </div>
    </div>
  );
}
