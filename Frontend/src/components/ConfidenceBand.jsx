import { formatHours } from '../utils/format.js';

/** Horizontal P10-P25-P50-P90 band for RUL, or honest null-RUL label. `max` sets the scale. */
export default function ConfidenceBand({ p10, p25, p50, p90, reason = null, max = 1500 }) {
  if (p50 === undefined && !reason) return null;
  if (p50 === undefined || p50 === null) {
    const isHealthy = reason === 'healthy';
    const isTripped = reason === 'tripped';
    const label = isHealthy
      ? 'Healthy, not estimable'
      : isTripped
        ? 'Pump tripped · 0 h remaining'
        : 'No trend yet';
    return (
      <div
        className={`status-chip ${isTripped ? 'critical' : isHealthy ? 'ok' : 'warning'}`}
        data-testid="rul-null-label"
        style={{ fontSize: '0.85rem' }}
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        <span>{label}</span>
      </div>
    );
  }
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
