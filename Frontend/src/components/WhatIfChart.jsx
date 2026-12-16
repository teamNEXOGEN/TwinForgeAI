import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

export default function WhatIfChart({ trajectory = [] }) {
  return (
    <div className="card">
      <h2>Projected failure risk (14 days)</h2>
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={trajectory} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="day" stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} />
          <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
          <Legend />
          <Line dataKey="baseline_risk" name="Baseline" stroke="#8a94a6" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
          <Line dataKey="scenario_risk" name="Scenario" stroke="#f0a02b" strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
