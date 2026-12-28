import { statusColor } from '../utils/colors.js';

const POS_LEGACY = {
  motor: [70, 50],
  bearings: [210, 50],
  impeller: [350, 50],
  casing: [490, 50],
  seal: [350, 140],
};

const POS_V2 = {
  motor: [62, 54],
  coupling: [176, 54],
  shaft: [292, 54],
  bearing: [292, 168],
  mechanical_seal: [408, 168],
  suction_line: [408, 112],
  impeller: [446, 54],
  volute_casing: [576, 36],
  wear_rings: [576, 124],
};

/** Nodes reachable downstream of the root cause (fault propagation path). */
export function downstreamOf(rootId, edges = []) {
  if (!rootId) return new Set();
  const seen = new Set([rootId]);
  const queue = [rootId];
  while (queue.length) {
    const cur = queue.shift();
    for (const e of edges) {
      if (e.from === cur && !seen.has(e.to)) {
        seen.add(e.to);
        queue.push(e.to);
      }
    }
  }
  return seen;
}

export default function ComponentGraphView({
  graph,
  components = [],
  rootCause = null,
  causalPath = [],
  primaryComponents = [],
  secondaryComponents = [],
  selectedId = null,
  onSelect = null,
}) {
  if (!graph) {
    return (
      <div className="card">
        <h2>Causal fault trace</h2>
        <div className="muted">Loading graph…</div>
      </div>
    );
  }

  const isV2 = graph.nodes.some((n) =>
    ['coupling', 'shaft', 'bearing', 'volute_casing', 'wear_rings', 'mechanical_seal', 'suction_line'].includes(n.id),
  );
  const posMap = isV2 ? POS_V2 : POS_LEGACY;
  const viewBox = isV2 ? '0 0 644 210' : '0 0 560 190';
  const nodeW = isV2 ? 96 : 88;
  const nodeH = isV2 ? 34 : 40;

  const status = (id) => {
    const found = components.find((c) => c.id === id);
    if (!found) return 'normal';
    if (found.status) return found.status;
    if (found.alert || (typeof found.index === 'number' && found.index >= 0.3)) {
      return typeof found.index === 'number' && found.index >= 0.7 ? 'critical' : 'warning';
    }
    return 'normal';
  };

  const effRoot = rootCause || (Array.isArray(causalPath) && causalPath.length ? causalPath[0] : null);
  const primarySet = new Set(Array.isArray(primaryComponents) && primaryComponents.length ? primaryComponents : (effRoot ? [effRoot] : []));
  const secondarySet = new Set(Array.isArray(secondaryComponents) ? secondaryComponents : []);
  const affected = downstreamOf(effRoot, graph.edges);
  const pathEdgeSet = new Set();
  const pathNodeSet = new Set(Array.isArray(causalPath) ? causalPath : []);
  for (let i = 0; i + 1 < causalPath.length; i += 1) {
    pathEdgeSet.add(`${causalPath[i]}->${causalPath[i + 1]}`);
  }

  const pos = (id) => posMap[id] || [60, 140];

  return (
    <div className="card tf-compact-card" data-testid="causal-graph-card">
      <h2>
        <span>Causal fault trace ({graph.nodes.length} nodes)</span>
        <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>
          {effRoot ? `Root cause: ${effRoot}` : 'No fault'}
        </span>
      </h2>
      <svg viewBox={viewBox} style={{ width: '100%', maxHeight: isV2 ? 104 : 190 }} role="img" aria-label="Component dependency graph">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0 0L10 5L0 10z" fill="#8a94a6" />
          </marker>
          <marker id="arrow-hot" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0 0L10 5L0 10z" fill="#e5484d" />
          </marker>
        </defs>
        {graph.edges.map((e) => {
          const [x1, y1] = pos(e.from);
          const [x2, y2] = pos(e.to);
          const inDownstream = Boolean(effRoot && affected.has(e.from) && affected.has(e.to));
          const inPath = pathEdgeSet.has(`${e.from}->${e.to}`);
          const hot = inDownstream || inPath;
          const dx = x2 - x1;
          const dy = y2 - y1;
          const len = Math.hypot(dx, dy) || 1;
          const sx = x1 + (dx / len) * (nodeW / 2 - 2);
          const sy = y1 + (dy / len) * (nodeH / 2) * (Math.abs(dy) > 4 ? 1.1 : 0);
          const ex = x2 - (dx / len) * (nodeW / 2 - 2);
          const ey = y2 - (dy / len) * (nodeH / 2) * (Math.abs(dy) > 4 ? 1.1 : 0);
          return (
            <g key={`${e.from}-${e.to}`} data-testid={`edge-${e.from}-${e.to}`} data-hot={hot ? 'true' : 'false'}>
              <line
                x1={sx}
                y1={sy}
                x2={ex}
                y2={ey}
                stroke={hot ? '#e5484d' : '#4a5568'}
                strokeWidth={hot ? 2.8 : 1.6}
                markerEnd={`url(#${hot ? 'arrow-hot' : 'arrow'})`}
              />
              <text x={(sx + ex) / 2} y={(sy + ey) / 2 - 4} fill="#8a94a6" fontSize="9" textAnchor="middle">
                {e.label}
              </text>
            </g>
          );
        })}
        {graph.nodes.map((n) => {
          const [x, y] = pos(n.id);
          const compObj = components.find((c) => c.id === n.id);
          const nodeRole = compObj?.role || (primarySet.has(n.id) ? 'primary' : (secondarySet.has(n.id) ? 'secondary' : 'healthy'));
          const isRoot = n.id === effRoot || nodeRole === 'primary';
          const isSecondary = nodeRole === 'secondary';
          const isSelected = n.id === selectedId;
          const inCausal = pathNodeSet.has(n.id);
          const st = status(n.id);
          return (
            <g
              key={n.id}
              data-testid={`node-${n.id}`}
              data-status={st}
              data-role={nodeRole}
              data-root={isRoot ? 'true' : 'false'}
              data-selected={isSelected ? 'true' : 'false'}
              style={{ cursor: onSelect ? 'pointer' : 'default' }}
              onClick={() => onSelect?.(n.id)}
            >
              {isSelected && (
                <rect
                  x={x - nodeW / 2 - 4}
                  y={y - nodeH / 2 - 4}
                  width={nodeW + 8}
                  height={nodeH + 8}
                  rx="10"
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="2"
                  strokeDasharray="4 2"
                />
              )}
              <rect
                x={x - nodeW / 2}
                y={y - nodeH / 2}
                width={nodeW}
                height={nodeH}
                rx="8"
                fill={inCausal ? '#251c27' : '#1c2431'}
                stroke={isSecondary ? '#94a3b8' : statusColor(st)}
                strokeWidth={isRoot ? 3.5 : isSelected ? 2.5 : 1.8}
                strokeDasharray={isSecondary ? '4 2' : undefined}
              />
              <text x={x} y={y + 4} fill="#e6edf6" fontSize={isV2 ? '10.5' : '12'} textAnchor="middle">
                {n.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
