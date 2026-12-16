export default function AnomalyAlerts({ alerts = [] }) {
  return (
    <div className="card">
      <h2>Alerts</h2>
      {alerts.length === 0 && <div className="muted">No active alerts. Behaviour matches load-conditioned expectation.</div>}
      {alerts.map((a) => (
        <div key={a.id} className={`alert ${a.level}`} role="alert">{a.message}</div>
      ))}
    </div>
  );
}
