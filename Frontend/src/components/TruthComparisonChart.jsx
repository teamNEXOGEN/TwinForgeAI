import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatNumber, formatPercent } from '../utils/format.js';

/**
 * Predicted RUL (P50 line + P10-P90 band) vs ground truth.
 * Ground truth is for EVALUATION ONLY: it is never part of live twin state.
 */
export default function TruthComparisonChart({ series = [], summary }) {
  const data = series.map((r) => ({ t: r.tick, band: [r.predicted_p10, r.predicted_p90], predicted: r.predicted_p50, truth: r.truth_rul }));
  return (
    <div className="card">
      <h2>
        <span>RUL: prediction vs ground truth</span>
        {summary && summary.n > 0 && (
          <span className="muted mono" data-testid="truth-summary">
            MAE {formatNumber(summary.mae_h, 1)} h · band coverage {formatPercent(summary.coverage)}
          </span>
        )}
      </h2>
      {data.length === 0 ? (
        <div className="muted">No evaluation data yet. Inject a fault scenario to generate a run.</div>
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={data} margin={{ top: 5, right: 12, left: -8, bottom: 0 }}>
            <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
            <XAxis dataKey="t" stroke="#8a94a6" tick={{ fontSize: 11 }} />
            <YAxis stroke="#8a94a6" tick={{ fontSize: 11 }} unit=" h" width={64} />
            <Tooltip contentStyle={{ background: '#151b24', border: '1px solid #263041' }} />
            <Legend />
            <Area dataKey="band" name="P10-P90 band" stroke="none" fill="#3da9fc33" isAnimationActive={false} />
            <Line dataKey="predicted" name="Predicted RUL (P50)" stroke="#3da9fc" strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="truth" name="Ground truth" stroke="#e6edf6" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      )}
      <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>Ground truth is used for evaluation only, never fed to the predictor.</div>
    </div>
  );
}
