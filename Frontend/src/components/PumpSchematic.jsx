import { statusColor } from '../utils/colors.js';

// Inline SVG so each component can be coloured live from twin state.
export default function PumpSchematic({ components = [] }) {
  const st = (id) => components.find((c) => c.id === id)?.status || 'normal';
  const col = (id) => statusColor(st(id));
  const part = (id, children) => (
    <g data-testid={`schematic-${id}`} data-status={st(id)}>{children}</g>
  );
  return (
    <div className="card">
      <h2>Pump digital twin</h2>
      <svg viewBox="0 20 520 220" role="img" aria-label="Centrifugal pump schematic" style={{ width: '100%' }}>
        <rect x="0" y="0" width="520" height="260" fill="none" />
        {/* piping */}
        <rect x="10" y="117" width="168" height="26" rx="4" fill="#2a3547" />
        <rect x="250" y="30" width="26" height="70" rx="4" fill="#2a3547" />
        <text x="14" y="112" fill="#8a94a6" fontSize="11">Suction</text>
        <text x="284" y="46" fill="#8a94a6" fontSize="11">Discharge</text>
        {part('casing', <circle cx="260" cy="130" r="82" fill="#1c2431" stroke={col('casing')} strokeWidth="5" />)}
        {part('impeller', (
          <g transform="translate(260 130)">
            <circle r="46" fill="none" stroke={col('impeller')} strokeWidth="4" />
            {[0, 60, 120, 180, 240, 300].map((a) => (
              <line key={a} x1="0" y1="0" x2="0" y2="-44" stroke={col('impeller')} strokeWidth="5" transform={`rotate(${a})`} />
            ))}
          </g>
        ))}
        {part('seal', <rect x="322" y="112" width="14" height="36" rx="3" fill={col('seal')} />)}
        {part('bearings', (
          <g>
            <rect x="342" y="116" width="26" height="28" rx="4" fill={col('bearings')} />
            <rect x="386" y="116" width="26" height="28" rx="4" fill={col('bearings')} />
            <rect x="366" y="126" width="22" height="8" fill="#4a5568" />
          </g>
        ))}
        {part('motor', <rect x="412" y="98" width="96" height="64" rx="8" fill="#1c2431" stroke={col('motor')} strokeWidth="5" />)}
        <text x="430" y="135" fill="#e6edf6" fontSize="13" fontWeight="700">MOTOR</text>
        <text x="236" y="228" fill="#8a94a6" fontSize="11">Impeller / Casing</text>
        <text x="336" y="104" fill="#8a94a6" fontSize="10">seal</text>
        <text x="350" y="160" fill="#8a94a6" fontSize="10">bearings</text>
      </svg>
    </div>
  );
}
