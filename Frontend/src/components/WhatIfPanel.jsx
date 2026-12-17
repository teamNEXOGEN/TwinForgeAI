import { useState } from 'react';

const DEFAULTS = { load_delta_pct: 0, ambient_delta_c: 0, delay_maintenance_days: 0 };

export default function WhatIfPanel({ onRun, loading }) {
  const [v, setV] = useState(DEFAULTS);
  const set = (k) => (e) => setV({ ...v, [k]: Number(e.target.value) });
  return (
    <div className="card">
      <h2>What-if levers</h2>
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
        <button className="btn primary" disabled={loading} onClick={() => onRun(v)}>{loading ? 'Running…' : 'Run simulation'}</button>
        <button className="btn" onClick={() => setV(DEFAULTS)}>Reset levers</button>
      </div>
    </div>
  );
}
