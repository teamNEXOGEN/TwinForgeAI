import { formatPercent } from '../utils/format.js';

export default function DiagnosisPanel({ diagnosis, highLoadNormal = false }) {
  const chain = Array.isArray(diagnosis?.causal_chain) ? diagnosis.causal_chain : [];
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
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="muted">No fault identified.</div>
          {highLoadNormal && (
            <div className="banner-calm" data-testid="high-load-calm-banner">
              Elevated temperature and motor current are within expected range for current high load (zero false alarm).
            </div>
          )}
        </div>
      ) : (
        <div>
          <div style={{ fontSize: 16, fontWeight: 600 }}>{diagnosis.label}</div>
          <div className="muted" style={{ marginTop: 2 }}>
            {diagnosis.sensor_fault ? 'Sensor fault (asset is not at fault)' : `Component: ${diagnosis.component}`} · confidence {formatPercent(diagnosis.confidence)}
          </div>
          {chain.length > 0 && !diagnosis.sensor_fault && (
            <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 4 }} data-testid="causal-chain">
              <span className="muted" style={{ fontSize: 12, marginRight: 4 }}>Causal path:</span>
              {chain.map((node, idx) => (
                <span key={node} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <span className="chip on" style={{ padding: '2px 8px', fontSize: 11 }}>{node}</span>
                  {idx < chain.length - 1 && <span className="muted" aria-hidden="true">→</span>}
                </span>
              ))}
            </div>
          )}
          <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
            {diagnosis.evidence.map((e) => <li key={e}>{e}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
