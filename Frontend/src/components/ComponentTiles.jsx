import ComponentTile from './ComponentTile.jsx';

export default function ComponentTiles({ components = [], selectedId = null, onSelect }) {
  return (
    <div className="card">
      <h2>
        <span>Component health</span>
        <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>Select to inspect</span>
      </h2>
      <div className="tiles">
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
