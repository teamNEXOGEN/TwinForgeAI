import { useState } from 'react';

const DEFAULTS = { load_delta_pct: 0, ambient_delta_c: 0, delay_maintenance_days: 0 };

const PRESETS = [
  { id: 'peak', label: 'Peak demand (+30% load)', values: { load_delta_pct: 30, ambient_delta_c: 0, delay_maintenance_days: 0 } },
  { id: 'heat', label: 'Heatwave (+12 °C)', values: { load_delta_pct: 0, ambient_delta_c: 12, delay_maintenance_days: 0 } },
  { id: 'delay', label: 'Delay PM (+7 d)', values: { load_delta_pct: 0, ambient_delta_c: 0, delay_maintenance_days: 7 } },
  { id: 'combined', label: 'Combined stress', values: { load_delta_pct: 30, ambient_delta_c: 10, delay_maintenance_days: 5 } },
  { id: 'shed', label: 'Load shed (-20%)', values: { load_delta_pct: -20, ambient_delta_c: 0, delay_maintenance_days: 0 } },
];

export default function WhatIfPanel({ onRun, loading }) {
  const [v, setV] = useState(DEFAULTS);
  const set = (k) => (e) => setV({ ...v, [k]: Number(e.target.value) });

  const applyPreset = (values) => {
    setV(values);
    onRun(values);
  };

  return (
    <div className="card">
      <h2>What-if levers</h2>
      <div style={{ marginBottom: 12 }}>
        <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>Pump counterfactual presets</div>
        <div className="btn-row" role="group" aria-label="What-if presets">
          {PRESETS.map((p) => (
            <button key={p.id} type="button" className="btn" disabled={loading} onClick={() => applyPreset(p.values)}>
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <label className="field">
        <span>Operating load change: <strong>{v.load_delta_pct > 0 ? '+' : ''}{v.load_delta_pct}%</strong></span>
        <input aria-label="Load change" type="range" min="-30" max="40" step="5" value={v.load_delta_pct} onChange={set('load_delta_pct')} />
      </label>
      <label className="field">
        <span>Ambient temperature change: <strong>{v.ambient_delta_c > 0 ? '+' : ''}{v.ambient_delta_c} °C</strong></span>
        <input aria-label="Ambient change" type="range" min="-10" max="20" step="1" value={v.ambient_delta_c} onChange={set('ambient_delta_c')} />
      </label>
      <label className="field">
        <span>Delay maintenance by: <strong>{v.delay_maintenance_days} days</strong></span>
        <input aria-label="Maintenance delay" type="range" min="0" max="14" step="1" value={v.delay_maintenance_days} onChange={set('delay_maintenance_days')} />
      </label>
      <div className="btn-row">
        <button type="button" className="btn primary" disabled={loading} onClick={() => onRun(v)}>{loading ? 'Running…' : 'Run simulation'}</button>
        <button type="button" className="btn" onClick={() => setV(DEFAULTS)}>Reset levers</button>
      </div>
    </div>
  );
}
