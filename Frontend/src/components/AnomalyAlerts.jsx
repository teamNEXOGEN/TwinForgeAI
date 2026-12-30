const isSensorAlert = (a) => a.role === 'sensor' || /sensor|stuck|dropout|drift/i.test(`${a.id || ''} ${a.message || ''}`);
const isSecondaryAlert = (a) => a.role === 'secondary' || a.level === 'muted' || /^secondary-/i.test(a.id || '');

export default function AnomalyAlerts({ alerts = [] }) {
  const sensorAlerts = alerts.filter(isSensorAlert);
  const secondaryAlerts = alerts.filter((a) => !isSensorAlert(a) && isSecondaryAlert(a));
  const assetAlerts = alerts.filter((a) => !isSensorAlert(a) && !isSecondaryAlert(a));

  return (
    <div className="card">
      <h2>
        <span>Alerts</span>
        {alerts.length > 0 && (
          <span className="muted" style={{ textTransform: 'none', letterSpacing: 0, fontSize: '0.72rem' }}>
            {assetAlerts.length} primary
            {secondaryAlerts.length > 0 ? ` · ${secondaryAlerts.length} possibly affected` : ''}
            {sensorAlerts.length > 0 ? ` · ${sensorAlerts.length} sensor` : ''}
          </span>
        )}
      </h2>
      {alerts.length === 0 && <div className="muted">No active alerts. Behaviour matches load-conditioned expectation.</div>}

      {assetAlerts.length > 0 && (
        <div style={{ display: 'grid', gap: 6, marginBottom: (secondaryAlerts.length || sensorAlerts.length) ? 8 : 0 }} data-testid="asset-fault-alerts">
          <div className="muted" style={{ fontSize: '0.72rem', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Primary Asset Fault{assetAlerts.length > 1 ? 's' : ''}
          </div>
          {assetAlerts.map((a) => (
            <div key={a.id} className={`alert ${a.level}`} role="alert">{a.message}</div>
          ))}
        </div>
      )}

      {secondaryAlerts.length > 0 && (
        <div style={{ display: 'grid', gap: 5, marginBottom: sensorAlerts.length ? 8 : 0 }} data-testid="secondary-affected-alerts">
          <div className="muted" style={{ fontSize: '0.72rem', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Possibly Affected (Shared Signals / Dependency)
          </div>
          {secondaryAlerts.map((a) => (
            <div key={a.id} className="alert muted" role="status">{a.message}</div>
          ))}
        </div>
      )}

      {sensorAlerts.length > 0 && (
        <div style={{ display: 'grid', gap: 6 }} data-testid="sensor-quality-warnings">
          <div className="muted" style={{ fontSize: '0.72rem', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Sensor &amp; Data Quality Warnings
          </div>
          {sensorAlerts.map((a) => (
            <div key={a.id} className="alert warning" role="alert">{a.message}</div>
          ))}
        </div>
      )}
    </div>
  );
}
