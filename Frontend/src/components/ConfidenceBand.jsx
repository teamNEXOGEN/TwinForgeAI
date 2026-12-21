import { formatHours } from '../utils/format.js';

/** Horizontal P10-P25-P50-P90 band for RUL. `max` sets the scale. */
export default function ConfidenceBand({ p10, p25, p50, p90, max = 1500 }) {
  if (p50 === undefined || p50 === null) return null;
  const pct = (v) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
  return (
    <div data-testid="confidence-band">
      <div style={{ position: 'relative', height: 14, background: '#0b0f15', borderRadius: 7 }}>
        <div style={{ position: 'absolute', left: pct(p10), width: `calc(${pct(p90)} - ${pct(p10)})`, top: 0, bottom: 0, background: '#3da9fc55', borderRadius: 7 }} />
        {p25 !== undefined && p25 !== null && (
          <div style={{ position: 'absolute', left: pct(p25), top: 0, bottom: 0, width: 2, background: '#fbbf24' }} title={`Conservative P25: ${formatHours(p25)}`} />
        )}
        <div style={{ position: 'absolute', left: pct(p50), top: -2, bottom: -2, width: 3, background: '#3da9fc' }} />
      </div>
      <div className="muted mono" style={{ fontSize: 12, marginTop: 4 }}>
        P10 {formatHours(p10)}
        {p25 !== undefined && p25 !== null ? ` · P25 ${formatHours(p25)} (cons.)` : ''}
        {' · '}<strong style={{ color: '#e6edf6' }}>P50 {formatHours(p50)}</strong> · P90 {formatHours(p90)}
      </div>
    </div>
  );
}
