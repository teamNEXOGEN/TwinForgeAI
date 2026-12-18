import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

export default function HealthChart({ history = [] }) {
  const data = history.map((h) => ({ t: h.tick, health: h.health_score, anomaly: h.anomaly_score }));
  return (
    <div className="card">
      <h2>Health &amp; anomaly score</h2>
      <ResponsiveContainer width="100%" height={180}>
        <AreaChart data={data} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="t" stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <Area type="monotone" dataKey="health" stroke="#2fb67c" fill="#2fb67c33" isAnimationActive={false} />
          <Area type="monotone" dataKey="anomaly" stroke="#e5484d" fill="#e5484d33" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
