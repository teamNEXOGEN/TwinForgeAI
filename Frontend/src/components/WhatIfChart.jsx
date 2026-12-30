import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export default function WhatIfChart({ trajectory = [], sensitivityBand = null }) {
  const chartData = trajectory.map((pt) => {
    const lo = pt.risk_min ?? pt.scenario_risk;
    const hi = pt.risk_max ?? pt.scenario_risk;
    return {
      ...pt,
      sensitivity_range: [lo, hi],
    };
  });

  return (
    <figure className="card" style={{ margin: 0 }} data-testid="whatif-chart">
      <h2>Projected failure risk & sensitivity band (14 days)</h2>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
          <XAxis dataKey="day" stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(d) => `D${d}`} />
          <YAxis domain={[0, 1]} stroke="#8a94a6" tick={{ fontSize: 11 }} tickFormatter={(v) => `${Math.round(v * 100)}%`} />
          <Tooltip
            contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
            formatter={(val, name) => {
              if (Array.isArray(val)) {
                return [`${Math.round(val[0] * 100)}%–${Math.round(val[1] * 100)}%`, name];
              }
              return [`${Math.round(Number(val) * 100)}%`, name];
            }}
          />
          <Legend />
          <Area
            type="monotone"
            dataKey="sensitivity_range"
            name="Sensitivity band (exp 2–4, +1–3%/°C)"
            stroke="none"
            fill="#38bdf8"
            fillOpacity={0.2}
            isAnimationActive={false}
          />
          <Line dataKey="baseline_risk" name="Baseline" stroke="#8a94a6" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
          <Line dataKey="scenario_risk" name="Scenario" stroke="#f0a02b" strokeWidth={2} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
      <figcaption className="muted" style={{ fontSize: '0.76rem', marginTop: 6 }}>
        Shaded area spans load exponents {'{2, 3, 4}'} and ambient coefficients {'{0.01, 0.02, 0.03}/°C'} around the counterfactual Monte Carlo trajectory.
        {sensitivityBand?.risk && (
          <span> Horizon risk envelope: {Math.round((sensitivityBand.risk.min ?? 0) * 100)}%–{Math.round((sensitivityBand.risk.max ?? 0) * 100)}%.</span>
        )}
      </figcaption>
    </figure>
  );
}
