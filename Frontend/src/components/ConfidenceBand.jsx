import { formatHours } from '../utils/format.js';

/** Horizontal P10-P25-P50-P90 band for RUL, or honest null/lower-bound/trend/withheld label. */
export default function ConfidenceBand({
  p10,
  p25,
  p50,
  p90,
  reason = null,
  display_mode: displayMode = null,
  reliable = null,
  out_of_envelope_score: ooeScore = null,
  widening_factor: widenFactor = null,
  rate_per_h: ratePerH = null,
  max = 1500,
}) {
  if (p50 === undefined && !reason && !displayMode) return null;

  if (displayMode === 'withheld' || reliable === false || reason === 'not_reliable') {
    return (
      <div
        className="status-chip warning"
        data-testid="rul-not-reliable-label"
        style={{ fontSize: '0.85rem' }}
        title={ooeScore != null ? `Out-of-envelope score: ${Number(ooeScore).toFixed(2)}` : undefined}
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
          <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
          <line x1="12" y1="9" x2="12" y2="13" />
          <line x1="12" y1="17" x2="12.01" y2="17" />
        </svg>
        <span>
          RUL not reliable
          {ooeScore != null ? ` · OOE ${Number(ooeScore).toFixed(2)}` : ''}
        </span>
      </div>
    );
  }

  if (p50 === undefined || p50 === null) {
    if ((displayMode === 'lower_bound' || reason === 'beyond_training_range') && p10 != null) {
      return (
        <div className="status-chip info" data-testid="rul-lower-bound-label" style={{ fontSize: '0.85rem' }}>
          <span>
            RUL &ge; {formatHours(p10)} (lower bound · beyond training range)
          </span>
        </div>
      );
    }
    if (displayMode === 'trend' || reason === 'beyond_training_range') {
      const ratePct = ratePerH != null ? `+${(Number(ratePerH) * 100).toFixed(2)}%/h` : 'positive trend';
      return (
        <div className="status-chip info" data-testid="rul-trend-only-label" style={{ fontSize: '0.85rem' }}>
          <span>Beyond training range · {ratePct}</span>
        </div>
      );
    }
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
  const isWidened = widenFactor != null && Number(widenFactor) > 1.05;
  return (
    <div data-testid="confidence-band">
      <div style={{ position: 'relative', height: 14, background: '#0b0f15', borderRadius: 7 }}>
        <div style={{ position: 'absolute', left: pct(p10), width: `calc(${pct(p90)} - ${pct(p10)})`, top: 0, bottom: 0, background: isWidened ? '#f0a02b55' : '#3da9fc55', borderRadius: 7 }} />
        {p25 !== undefined && p25 !== null && (
          <div style={{ position: 'absolute', left: pct(p25), top: 0, bottom: 0, width: 2, background: '#fbbf24' }} title={`Conservative P25: ${formatHours(p25)}`} />
        )}
        <div style={{ position: 'absolute', left: pct(p50), top: -2, bottom: -2, width: 3, background: '#3da9fc' }} />
      </div>
      <div className="muted mono" style={{ fontSize: 12, marginTop: 4 }}>
        P10 {formatHours(p10)}
        {p25 !== undefined && p25 !== null ? ` · P25 ${formatHours(p25)} (cons.)` : ''}
        {' · '}<strong style={{ color: '#e6edf6' }}>P50 {formatHours(p50)}</strong> · P90 {formatHours(p90)}
        {isWidened ? ` · Widened ×${Number(widenFactor).toFixed(2)}` : ''}
      </div>
    </div>
  );
}
