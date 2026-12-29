export default function FailureModePanel({ modes = {}, active }) {
  return (
    <div className="card">
      <h2>Failure-mode signatures</h2>
      {Object.entries(modes).map(([key, m]) => (
        <div key={key} style={{ marginBottom: 8, opacity: !active || active === key ? 1 : 0.55 }} data-testid={`fm-${key}`}>
          <strong>{m.label}</strong> <span className="muted">({m.component})</span>
          <div className="muted" style={{ fontSize: 12 }}>{m.signature.join(' · ')}</div>
        </div>
      ))}
    </div>
  );
}
