import { statusColor } from '../utils/colors.js';
import { formatNumber, formatPercent } from '../utils/format.js';
import { PUMP_SUBSYSTEMS } from '../utils/pumpMetrics.js';

const PART_IDS = ['impeller', 'casing', 'seal', 'bearings', 'motor'];

// Inline interactive centrifugal water pump twin SVG driven live by telemetry & component state.
export default function PumpSchematic({
  components = [],
  telemetry = {},
  rootCause = null,
  selectedId = null,
  onSelect,
}) {
  const getComp = (id) => components.find((c) => c.id === id);
  const st = (id) => getComp(id)?.status || 'normal';
  const col = (id) => statusColor(st(id));
  const activeId = selectedId && PUMP_SUBSYSTEMS[selectedId] ? selectedId : rootCause && PUMP_SUBSYSTEMS[rootCause] ? rootCause : null;
  const activeMeta = activeId ? PUMP_SUBSYSTEMS[activeId] : null;
  const activeComp = activeId ? getComp(activeId) : null;

  const part = (id, children) => (
    <g
      data-testid={`schematic-${id}`}
      data-status={st(id)}
      style={{ cursor: onSelect ? 'pointer' : 'default' }}
      onClick={() => onSelect?.(activeId === id ? null : id)}
    >
      {children}
    </g>
  );

  const flow = telemetry?.flow_m3h;
  const pSuc = telemetry?.suction_pressure_bar;
  const pDis = telemetry?.discharge_pressure_bar;
  const vib = telemetry?.vibration_mm_s;
  const brgTemp = telemetry?.bearing_temp_c;
  const curA = telemetry?.motor_current_a;

  return (
    <div className="card">
      <h2>
        <span>Pump digital twin</span>
        <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>
          {activeMeta ? `Inspecting: ${activeMeta.name}` : 'Click subsystem to inspect'}
        </span>
      </h2>
      <svg viewBox="0 12 520 236" role="img" aria-label="Centrifugal water pump schematic" style={{ width: '100%', display: 'block' }}>
        <rect x="0" y="12" width="520" height="236" fill="none" />
        {/* Suction & discharge piping + animated water flow streamlines */}
        <rect x="10" y="117" width="170" height="26" rx="4" fill="#1e2a3b" stroke="#314157" strokeWidth="1.5" />
        <rect x="247" y="28" width="26" height="72" rx="4" fill="#1e2a3b" stroke="#314157" strokeWidth="1.5" />
        <line x1="16" y1="130" x2="174" y2="130" stroke="#38bdf8" strokeWidth="2.5" className="flow-dash" />
        <line x1="260" y1="96" x2="260" y2="32" stroke="#38bdf8" strokeWidth="2.5" className="flow-dash" />
        <polygon points="260,24 254,34 266,34" fill="#38bdf8" />

        <text x="14" y="109" fill="#95a3b8" fontSize="10.5">
          Suction {pSuc !== undefined ? `· ${formatNumber(pSuc, 2)} bar` : ''}
        </text>
        <text x="282" y="42" fill="#95a3b8" fontSize="10.5">
          Discharge {pDis !== undefined ? `· ${formatNumber(pDis, 2)} bar` : ''}
        </text>
        {flow !== undefined && (
          <text x="14" y="159" fill="#38bdf8" fontSize="10.5" fontWeight="600">
            Q = {formatNumber(flow, 1)} m³/h
          </text>
        )}

        {/* Volute casing */}
        {part('casing', (
          <g>
            <circle
              cx="260"
              cy="130"
              r="82"
              fill="#192231"
              stroke={col('casing')}
              strokeWidth={activeId === 'casing' ? 7 : 5}
            />
            {rootCause === 'casing' && <circle cx="260" cy="130" r="89" fill="none" stroke="#e5484d" strokeDasharray="6 4" strokeWidth="2" />}
          </g>
        ))}

        {/* Impeller */}
        {part('impeller', (
          <g transform="translate(260 130)">
            <circle r="46" fill="#121923" stroke={col('impeller')} strokeWidth={activeId === 'impeller' ? 5.5 : 4} />
            {[0, 60, 120, 180, 240, 300].map((a) => (
              <line key={a} x1="0" y1="0" x2="0" y2="-43" stroke={col('impeller')} strokeWidth="5" strokeLinecap="round" transform={`rotate(${a})`} />
            ))}
            <circle r="9" fill={col('impeller')} />
          </g>
        ))}

        {/* Mechanical seal */}
        {part('seal', (
          <rect
            x="322"
            y="112"
            width="14"
            height="36"
            rx="3"
            fill={col('seal')}
            stroke={activeId === 'seal' ? '#edf3fa' : 'none'}
            strokeWidth="2"
          />
        ))}

        {/* Shaft & bearings */}
        {part('bearings', (
          <g>
            <rect x="342" y="116" width="26" height="28" rx="4" fill={col('bearings')} stroke={activeId === 'bearings' ? '#edf3fa' : 'none'} strokeWidth="2" />
            <rect x="386" y="116" width="26" height="28" rx="4" fill={col('bearings')} stroke={activeId === 'bearings' ? '#edf3fa' : 'none'} strokeWidth="2" />
            <rect x="366" y="126" width="22" height="8" fill="#526075" />
          </g>
        ))}

        {/* Drive motor */}
        {part('motor', (
          <g>
            <rect
              x="412"
              y="98"
              width="96"
              height="64"
              rx="8"
              fill="#192231"
              stroke={col('motor')}
              strokeWidth={activeId === 'motor' ? 6.5 : 5}
            />
            <text x="460" y="128" fill="#edf3fa" fontSize="13" fontWeight="700" textAnchor="middle">MOTOR</text>
            <text x="460" y="145" fill="#95a3b8" fontSize="10" textAnchor="middle">
              {curA !== undefined ? `${formatNumber(curA, 1)} A` : '2900 rpm'}
            </text>
          </g>
        ))}

        <text x="260" y="232" fill="#95a3b8" fontSize="11" textAnchor="middle">Impeller / Volute Casing</text>
        <text x="329" y="102" fill="#95a3b8" fontSize="10" textAnchor="middle">Seal</text>
        <text x="377" y="160" fill="#95a3b8" fontSize="10" textAnchor="middle">Bearings</text>
        {(vib !== undefined || brgTemp !== undefined) && (
          <text x="377" y="176" fill="#f0a02b" fontSize="10" textAnchor="middle">
            {vib !== undefined ? `${formatNumber(vib, 1)} mm/s` : ''} {brgTemp !== undefined ? `· ${formatNumber(brgTemp, 0)}°C` : ''}
          </text>
        )}
      </svg>

      <div className="sig-chips" role="group" aria-label="Pump subsystem quick select" style={{ marginTop: 8, marginBottom: 0 }}>
        {PART_IDS.map((id) => (
          <button
            key={id}
            type="button"
            className={`chip ${activeId === id ? 'on' : ''}`}
            onClick={() => onSelect?.(activeId === id ? null : id)}
            aria-pressed={activeId === id}
          >
            {PUMP_SUBSYSTEMS[id].name}
          </button>
        ))}
      </div>

      {activeMeta && (
        <div className="inspector" data-testid="subsystem-inspector">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <strong>{activeMeta.name}</strong>
            {activeComp && (
              <span className={`badge ${activeComp.status}`}>
                {activeComp.status} · {formatPercent(activeComp.health)}
              </span>
            )}
          </div>
          <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{activeMeta.role}</div>
          <div style={{ fontSize: 12, marginTop: 6 }}>
            <strong>Primary signals:</strong> {activeMeta.signals.join(' · ')}
          </div>
          <div style={{ fontSize: 12, marginTop: 4 }}>
            <strong>Target fault mode:</strong> {activeMeta.faultMode}
          </div>
          <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 12 }}>
            {activeMeta.checks.map((c) => <li key={c}>{c}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
