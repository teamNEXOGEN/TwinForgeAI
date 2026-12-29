import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { historyElapsedHours } from '../utils/format.js';

export default function HealthChart({ history = [] }) {
  const elapsedHours = historyElapsedHours(history);
  const data = history.map((h, idx) => ({ t_h: elapsedHours[idx], health: h.health_score, anomaly: h.anomaly_score }));
  return (
    <div className="card">
      <h2>Health &amp; anomaly score</h2>
      <ResponsiveContainer width="100%" height={195}>
        <AreaChart data={data} margin={{ top: 5, right: 12, left: -20, bottom: 16 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis
            dataKey="t_h"
            type="number"
            domain={['dataMin', 'dataMax']}
            stroke="#8a94a6"
            tick={{ fontSize: 11 }}
            tickFormatter={(v) => `${Number(v).toFixed(1)} h`}
            label={{ value: 'Elapsed Twin Time (h)', position: 'insideBottom', offset: -10, fill: '#8a94a6', fontSize: 10 }}
          />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <Tooltip
            contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
            labelFormatter={(v) => `Elapsed time: ${Number(v).toFixed(2)} h`}
          />
          <Area type="monotone" dataKey="health" stroke="#2fb67c" fill="#2fb67c33" isAnimationActive={false} />
          <Area type="monotone" dataKey="anomaly" stroke="#e5484d" fill="#e5484d33" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
