import { useState } from 'react';

const DEFAULTS = {
  load_delta_pct: 0,
  ambient_delta_c: 0,
  delay_maintenance_days: 0,
  component: 'bearings',
  extra_damage_pct: 0,
  sensor_fault: 'none',
  repair_enabled: false,
  repair_at_h: 24,
};

const PRESETS = [
  { id: 'peak', label: 'Peak demand (+30% load)', values: { ...DEFAULTS, load_delta_pct: 30 } },
  { id: 'heat', label: 'Heatwave (+12 °C)', values: { ...DEFAULTS, ambient_delta_c: 12 } },
  { id: 'degrade', label: 'Component wear (+35%)', values: { ...DEFAULTS, component: 'bearings', extra_damage_pct: 35 } },
  { id: 'sensor', label: 'Sensor stuck stress', values: { ...DEFAULTS, sensor_fault: 'stuck' } },
  { id: 'repair', label: 'Repair @ 24h', values: { ...DEFAULTS, repair_enabled: true, repair_at_h: 24 } },
  { id: 'delay', label: 'Delay PM (+7 d)', values: { ...DEFAULTS, delay_maintenance_days: 7 } },
  { id: 'combined', label: 'Combined stress', values: { ...DEFAULTS, load_delta_pct: 30, ambient_delta_c: 10, delay_maintenance_days: 5 } },
  { id: 'shed', label: 'Load shed (-20%)', values: { ...DEFAULTS, load_delta_pct: -20 } },
];

function buildPayload(v) {
  const base = {
    load_delta_pct: v.load_delta_pct,
    ambient_delta_c: v.ambient_delta_c,
    delay_maintenance_days: v.delay_maintenance_days,
  };
  if (v.extra_damage_pct > 0 || v.sensor_fault !== 'none') {
    base.component = v.component;
    base.extra_damage_pct = v.extra_damage_pct;
    base.sensor_fault = v.sensor_fault;
  }
  if (v.repair_enabled) {
    base.repair_at_h = v.repair_at_h;
  }
  return base;
}

export default function WhatIfPanel({ onRun, loading }) {
  const [v, setV] = useState(DEFAULTS);
  const setNum = (k) => (e) => setV({ ...v, [k]: Number(e.target.value) });
  const setStr = (k) => (e) => setV({ ...v, [k]: e.target.value });

  const applyPreset = (values) => {
    setV(values);
    onRun(buildPayload(values));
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
        <input aria-label="Load change" type="range" min="-30" max="40" step="5" value={v.load_delta_pct} onChange={setNum('load_delta_pct')} />
      </label>
      <label className="field">
        <span>Ambient temperature change: <strong>{v.ambient_delta_c > 0 ? '+' : ''}{v.ambient_delta_c} °C</strong></span>
        <input aria-label="Ambient change" type="range" min="-10" max="20" step="1" value={v.ambient_delta_c} onChange={setNum('ambient_delta_c')} />
      </label>
      <label className="field">
        <span>Delay maintenance by: <strong>{v.delay_maintenance_days} days</strong></span>
        <input aria-label="Maintenance delay" type="range" min="0" max="14" step="1" value={v.delay_maintenance_days} onChange={setNum('delay_maintenance_days')} />
      </label>

      <div className="grid cols-2" style={{ gap: 10 }}>
        <label className="field">
          <span>Target component</span>
          <select aria-label="Target component" className="input-text" value={v.component} onChange={setStr('component')}>
            <option value="bearings">Shaft Bearings</option>
            <option value="impeller">Centrifugal Impeller</option>
            <option value="motor">Drive Motor</option>
            <option value="seal">Mechanical Seal</option>
            <option value="casing">Volute Casing</option>
          </select>
        </label>
        <label className="field">
          <span>Sensor disruption</span>
          <select aria-label="Sensor disruption" className="input-text" value={v.sensor_fault} onChange={setStr('sensor_fault')}>
            <option value="none">None (Nominal telemetry)</option>
            <option value="stuck">Stuck channel</option>
            <option value="dropout">Sensor dropout</option>
            <option value="drift">Sensor drift</option>
          </select>
        </label>
      </div>

      <label className="field">
        <span>Component degradation shock: <strong>+{v.extra_damage_pct}%</strong></span>
        <input aria-label="Component degradation" type="range" min="0" max="60" step="5" value={v.extra_damage_pct} onChange={setNum('extra_damage_pct')} />
      </label>

      <div className="field" style={{ display: 'grid', gap: 6 }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={v.repair_enabled}
            onChange={(e) => setV({ ...v, repair_enabled: e.target.checked })}
          />
          <span>Schedule proactive repair at hour: <strong>{v.repair_enabled ? `${v.repair_at_h}h` : 'Disabled'}</strong></span>
        </label>
        {v.repair_enabled && (
          <input aria-label="Planned repair hour" type="range" min="0" max="168" step="6" value={v.repair_at_h} onChange={setNum('repair_at_h')} />
        )}
      </div>

      <div className="btn-row">
        <button type="button" className="btn primary" disabled={loading} onClick={() => onRun(buildPayload(v))}>{loading ? 'Running…' : 'Run simulation'}</button>
        <button type="button" className="btn" onClick={() => setV(DEFAULTS)}>Reset levers</button>
      </div>
    </div>
  );
}
