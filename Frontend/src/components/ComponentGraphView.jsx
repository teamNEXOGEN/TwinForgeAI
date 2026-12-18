import { statusColor } from '../utils/colors.js';

const POS = { motor: [70, 50], bearings: [210, 50], impeller: [350, 50], casing: [490, 50], seal: [350, 140] };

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

export default function ComponentGraphView({ graph, components = [], rootCause }) {
  if (!graph) return <div className="card"><h2>Causal fault trace</h2><div className="muted">Loading graph…</div></div>;
  const status = (id) => components.find((c) => c.id === id)?.status || 'normal';
  const affected = downstreamOf(rootCause, graph.edges);
  const pos = (id) => POS[id] || [60, 140];
  return (
    <div className="card">
      <h2>
        <span>Causal fault trace</span>
        <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>{rootCause ? `Root cause: ${rootCause}` : 'No fault'}</span>
      </h2>
      <svg viewBox="0 0 560 190" style={{ width: '100%' }} role="img" aria-label="Component dependency graph">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#8a94a6" /></marker>
          <marker id="arrow-hot" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#e5484d" /></marker>
        </defs>
        {graph.edges.map((e) => {
          const [x1, y1] = pos(e.from); const [x2, y2] = pos(e.to);
          const hot = rootCause && affected.has(e.from) && affected.has(e.to);
          const dx = x2 - x1; const dy = y2 - y1; const len = Math.hypot(dx, dy) || 1;
          const sx = x1 + (dx / len) * 46; const sy = y1 + (dy / len) * 20 * (Math.abs(dy) > 0 ? 1.2 : 0);
          const ex = x2 - (dx / len) * 46; const ey = y2 - (dy / len) * 20 * (Math.abs(dy) > 0 ? 1.2 : 0);
          return (
            <g key={`${e.from}-${e.to}`} data-testid={`edge-${e.from}-${e.to}`} data-hot={hot ? 'true' : 'false'}>
              <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={hot ? '#e5484d' : '#4a5568'} strokeWidth={hot ? 3 : 2} markerEnd={`url(#${hot ? 'arrow-hot' : 'arrow'})`} />
              <text x={(sx + ex) / 2} y={(sy + ey) / 2 - 6} fill="#8a94a6" fontSize="10" textAnchor="middle">{e.label}</text>
            </g>
          );
        })}
        {graph.nodes.map((n) => {
          const [x, y] = pos(n.id);
          const isRoot = n.id === rootCause;
          return (
            <g key={n.id} data-testid={`node-${n.id}`} data-status={status(n.id)} data-root={isRoot ? 'true' : 'false'}>
              <rect x={x - 44} y={y - 20} width="88" height="40" rx="8" fill="#1c2431" stroke={statusColor(status(n.id))} strokeWidth={isRoot ? 4 : 2} />
              <text x={x} y={y + 4} fill="#e6edf6" fontSize="12" textAnchor="middle">{n.label}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
