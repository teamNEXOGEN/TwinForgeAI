import { formatPercent } from '../utils/format.js';

export default function DiagnosisPanel({ diagnosis }) {
  return (
    <div className="card">
      <h2>
        <span>Diagnosis</span>
        {diagnosis && (
          <span className={`badge ${diagnosis.sensor_fault ? 'warning' : 'critical'}`}>
            {diagnosis.sensor_fault ? 'Sensor fault' : 'Asset fault'}
          </span>
        )}
      </h2>
      {!diagnosis ? (
        <div className="muted">No fault identified.</div>
      ) : (
        <div>
          <div style={{ fontSize: 16, fontWeight: 600 }}>{diagnosis.label}</div>
          <div className="muted" style={{ marginTop: 2 }}>
            {diagnosis.sensor_fault ? 'Sensor fault (asset is not at fault)' : `Component: ${diagnosis.component}`} · confidence {formatPercent(diagnosis.confidence)}
          </div>
          <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
            {diagnosis.evidence.map((e) => <li key={e}>{e}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
