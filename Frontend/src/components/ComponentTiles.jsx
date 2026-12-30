import ComponentTile from './ComponentTile.jsx';

export default function ComponentTiles({ components = [], selectedId = null, onSelect }) {
  const isNineGrid = components.length >= 6;
  return (
    <div className="card tf-compact-card" data-testid="component-tiles-card">
      <h2>
        <span>Component health ({components.length})</span>
        <span className="muted" style={{ textTransform: 'none', letterSpacing: 0, fontSize: '0.72rem' }}>
          Sorted by risk · click to inspect
        </span>
      </h2>
      <div className={`tiles${isNineGrid ? ' tiles-grid-9' : ''}`}>
        {components.map((c) => (
          <ComponentTile
            key={c.id}
            component={c}
            selected={selectedId === c.id}
            onSelect={onSelect}
          />
        ))}
      </div>
    </div>
  );
}
