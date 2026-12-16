import ComponentTile from './ComponentTile.jsx';

export default function ComponentTiles({ components = [] }) {
  return (
    <div className="card">
      <h2>Component health</h2>
      <div className="tiles">
        {components.map((c) => (
          <ComponentTile key={c.id} component={c} />
        ))}
      </div>
    </div>
  );
}
