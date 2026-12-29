import { formatPercent } from '../utils/format.js';
import { COMPONENT_META_V2 } from '../utils/v2Adapter.js';

export default function DiagnosisPanel({
  diagnosis,
  diagnosisV2 = null,
  highLoadNormal = false,
  selectedId = null,
  onSelect = null,
}) {
  const v2 = diagnosisV2;
  const top3 = Array.isArray(v2?.top3) ? v2.top3 : [];
  const top1 = top3[0] || null;
  const isSensorFault = diagnosis ? Boolean(diagnosis.sensor_fault) : v2?.verdict === 'sensor';
  const hasFault = Boolean(diagnosis || v2);

  const label = diagnosis?.label
    || (isSensorFault ? 'Sensor fault detected' : (top1?.mode ? top1.mode.replace(/_/g, ' ') : null));
  const component = diagnosis?.component || top1?.component || null;
  const confidence = diagnosis?.confidence ?? top1?.probability ?? null;
  const chain = Array.isArray(diagnosis?.causal_chain)
    ? diagnosis.causal_chain
    : (Array.isArray(v2?.causal_path) ? v2.causal_path : []);
  const primaryFaults = Array.isArray(v2?.primary_faults) && v2.primary_faults.length
    ? v2.primary_faults
    : (Array.isArray(diagnosis?.primary_faults) ? diagnosis.primary_faults : []);
  const secondaryComps = Array.isArray(v2?.secondary_components) && v2.secondary_components.length
    ? v2.secondary_components
    : (Array.isArray(diagnosis?.secondary_components) ? diagnosis.secondary_components : []);
  const evidence = diagnosis?.evidence || v2?.reasons || [];

  const compLabel = selectedId ? (COMPONENT_META_V2[selectedId]?.label || selectedId) : null;

  return (
    <div className="card tf-compact-card" data-testid="diagnosis-panel">
      <h2>
        <span>Diagnosis</span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          {compLabel && (
            <span className="badge ok" data-testid="diagnosis-selected-comp">
              Inspecting: {compLabel}
            </span>
          )}
          {hasFault && (
            <span className={`badge ${isSensorFault ? 'warning' : 'critical'}`}>
              {isSensorFault ? 'Sensor fault' : 'Asset fault'}
            </span>
          )}
        </span>
      </h2>
      {!hasFault ? (
        <div style={{ display: 'grid', gap: 6 }}>
          <div className="muted" style={{ fontSize: '0.8rem' }}>No fault identified.</div>
          {highLoadNormal && (
            <div className="banner-calm" data-testid="high-load-calm-banner">
              Elevated temperature and motor current are within expected range for current high load (zero false alarm).
            </div>
          )}
        </div>
      ) : (
        <div>
          <div style={{ fontSize: 15, fontWeight: 600 }}>{label}</div>
          <div className="muted" style={{ marginTop: 2, fontSize: '0.78rem' }}>
            {isSensorFault
              ? 'Sensor fault (asset is not at fault)'
              : (primaryFaults.length > 1
                ? `Primary components (${primaryFaults.length}): ${primaryFaults.map((pf) => `${pf.component} (${String(pf.mode || '').replace(/_/g, ' ')})`).join(' · ')}`
                : `Component: ${component || '–'}`)}{' '}
            · confidence {formatPercent(confidence)}
          </div>

          {secondaryComps.length > 0 && !isSensorFault && (
            <div className="muted" style={{ marginTop: 4, fontSize: '0.74rem' }} data-testid="diagnosis-secondary-comps">
              Possibly affected: {secondaryComps.join(', ')}
            </div>
          )}

          {top3.length > 0 && !isSensorFault && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }} data-testid="diagnosis-top3">
              {top3.map((cand) => {
                const active = cand.component && cand.component === selectedId;
                return (
                  <button
                    key={`${cand.mode}-${cand.component}`}
                    type="button"
                    className={`chip ${active ? 'on' : ''}`}
                    style={{ fontSize: 11, padding: '2px 7px', cursor: onSelect && cand.component ? 'pointer' : 'default' }}
                    onClick={() => cand.component && onSelect?.(cand.component)}
                  >
                    {cand.mode.replace(/_/g, ' ')} ({cand.component}) · {formatPercent(cand.probability)}
                  </button>
                );
              })}
            </div>
          )}

          {chain.length > 0 && !isSensorFault && (
            <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 4 }} data-testid="causal-chain">
              <span className="muted" style={{ fontSize: 11, marginRight: 4 }}>Causal path:</span>
              {chain.map((node, idx) => (
                <span key={node} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <button
                    type="button"
                    className={`chip ${node === selectedId || !selectedId ? 'on' : ''}`}
                    style={{ padding: '2px 7px', fontSize: 11, cursor: onSelect ? 'pointer' : 'default' }}
                    onClick={() => onSelect?.(node)}
                  >
                    {node}
                  </button>
                  {idx < chain.length - 1 && <span className="muted" aria-hidden="true">→</span>}
                </span>
              ))}
            </div>
          )}

          {evidence.length > 0 && (
            <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: '0.78rem' }}>
              {evidence.slice(0, 3).map((e) => <li key={e}>{e}</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
