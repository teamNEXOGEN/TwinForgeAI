import { formatHours, formatPercent } from '../utils/format.js';
import { statusColor } from '../utils/colors.js';
import { STATUS_LABELS } from '../constants.js';
import { componentStateChip } from '../utils/v2Adapter.js';

function MiniSparkline({ values = [], color = '#22e5a8', id }) {
  if (!Array.isArray(values) || values.length < 2) {
    return (
      <svg width="46" height="16" viewBox="0 0 46 16" aria-hidden="true" data-testid={`spark-${id}`}>
        <line x1="2" y1="8" x2="44" y2="8" stroke="rgba(148,163,184,0.35)" strokeWidth="1.2" strokeDasharray="2 2" />
      </svg>
    );
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(max - min, 2);
  const pts = values
    .map((v, i) => {
      const x = (i / (values.length - 1)) * 42 + 2;
      const y = 14 - ((v - min) / span) * 11;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
  return (
    <svg width="46" height="16" viewBox="0 0 46 16" aria-hidden="true" data-testid={`spark-${id}`}>
      <polyline fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" points={pts} />
    </svg>
  );
}

function formatCompactRul(rul) {
  if (!rul) return 'No trend yet';
  if (rul.display_mode === 'withheld' || rul.reliable === false || rul.reason === 'not_reliable') {
    return 'RUL not reliable';
  }
  if (rul.p50 === undefined || rul.p50 === null) {
    if ((rul.display_mode === 'lower_bound' || rul.reason === 'beyond_training_range') && rul.p10 != null) {
      return `RUL >= ${formatHours(rul.p10)}`;
    }
    if (rul.display_mode === 'trend' || rul.reason === 'beyond_training_range') {
      return 'Beyond train · trend';
    }
    if (rul.reason === 'healthy') return 'Healthy, not estimable';
    if (rul.reason === 'tripped') return 'Tripped · 0 h';
    return 'No trend yet';
  }
  return `RUL ${formatHours(rul.p50)} [${formatHours(rul.p10)}–${formatHours(rul.p90)}]`;
}

export default function ComponentTile({ component, selected = false, onSelect }) {
  const {
    id,
    name,
    health,
    healthFrac,
    status = 'normal',
    role = 'healthy',
    role_reason = null,
    risk,
    index,
    chip,
    rul,
    sparkline = [],
    data_quality,
  } = component;

  const pctFrac = typeof healthFrac === 'number'
    ? healthFrac
    : (typeof health === 'number' ? (health > 1.0001 ? health / 100 : health) : null);

  const chipMeta = chip || (data_quality ? componentStateChip(component) : null);
  const chipLabel = chipMeta ? chipMeta.label : (STATUS_LABELS[status] || status);
  const chipTone = chipMeta ? chipMeta.tone : status;
  const barPct = pctFrac !== null ? Math.max(0, Math.min(100, Math.round(pctFrac * 100))) : 0;
  const effRisk = risk !== undefined ? risk : index;
  const isSecondary = role === 'secondary' || chipMeta?.key === 'secondary';
  const tileClassStatus = isSecondary ? 'secondary' : status;
  const stroke = isSecondary ? '#94a3b8' : statusColor(status);

  const body = (
    <>
      <div className="row" style={{ alignItems: 'center', gap: 4 }}>
        <strong style={{ fontSize: '0.8rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {name || id}
        </strong>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
          <span className={`badge ${chipTone}`} data-testid={`chip-${id}`}>{chipLabel}</span>
          <span className="mono" style={{ fontSize: '0.78rem', fontWeight: 700 }}>{formatPercent(pctFrac)}</span>
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 4 }}>
        <div className="bar" style={{ flex: 1, marginTop: 0 }}>
          <span style={{ width: `${barPct}%`, background: stroke }} />
        </div>
        <MiniSparkline values={sparkline} color={stroke} id={id} />
      </div>

      <div
        className="muted mono"
        style={{
          fontSize: '0.68rem',
          marginTop: 4,
          display: 'flex',
          justifyContent: 'space-between',
          gap: 6,
          whiteSpace: 'nowrap',
          overflow: 'hidden',
        }}
      >
        <span title={formatCompactRul(rul)} style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {rul ? formatCompactRul(rul) : (effRisk !== undefined && effRisk !== null ? `Risk ${formatPercent(effRisk)}` : '–')}
        </span>
        {effRisk !== undefined && effRisk !== null && (
          <span style={{ flexShrink: 0 }}>Risk {formatPercent(effRisk)}</span>
        )}
      </div>
    </>
  );

  if (onSelect) {
    return (
      <button
        type="button"
        className={`tile ${tileClassStatus}${selected ? ' selected' : ''}`}
        data-testid={`tile-${id}`}
        data-role={role}
        title={role_reason || undefined}
        aria-pressed={selected}
        onClick={() => onSelect(id)}
      >
        {body}
      </button>
    );
  }

  return (
    <div className={`tile ${status}`} data-testid={`tile-${id}`}>
      {body}
    </div>
  );
}
