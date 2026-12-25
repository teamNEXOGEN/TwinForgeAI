import { useEffect, useId, useRef, useState } from 'react';

export const DEBOUNCE_MS = 250;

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

export function buildPayload(v) {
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

export default function WhatIfPanel({ onRun, loading = false, error = null }) {
  const [v, setV] = useState(DEFAULTS);
  const [pendingDebounce, setPendingDebounce] = useState(false);
  const timerRef = useRef(null);
  const uid = useId();

  const clearTimer = () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setPendingDebounce(false);
  };

  useEffect(() => () => clearTimer(), []);

  const scheduleDebouncedRun = (nextState) => {
    clearTimer();
    setPendingDebounce(true);
    timerRef.current = setTimeout(() => {
      timerRef.current = null;
      setPendingDebounce(false);
      onRun(buildPayload(nextState));
    }, DEBOUNCE_MS);
  };

  const updateAndDebounce = (updater) => {
    setV((prev) => {
      const next = typeof updater === 'function' ? updater(prev) : { ...prev, ...updater };
      scheduleDebouncedRun(next);
      return next;
    });
  };

  const runNow = (stateValues) => {
    clearTimer();
    setV(stateValues);
    onRun(buildPayload(stateValues));
  };

  const setNum = (k) => (e) => {
    const val = Number(e.target.value);
    updateAndDebounce((prev) => ({ ...prev, [k]: val }));
  };

  const setStr = (k) => (e) => {
    const val = e.target.value;
    updateAndDebounce((prev) => ({ ...prev, [k]: val }));
  };

  const loadId = `${uid}-load`;
  const ambId = `${uid}-ambient`;
  const dmgId = `${uid}-damage`;
  const repToggleId = `${uid}-repair-toggle`;
  const repSliderId = `${uid}-repair-time`;
  const delayId = `${uid}-delay`;
  const compId = `${uid}-comp`;
  const faultId = `${uid}-fault`;

  return (
    <div className="card" data-testid="whatif-panel">
      <h2>
        <span>What-if levers (4-lever control)</span>
        {(loading || pendingDebounce) && (
          <span className="status-chip info" style={{ fontSize: '0.75rem' }} data-testid="whatif-updating-status">
            {loading ? 'Running simulation…' : 'Updating in 250 ms…'}
          </span>
        )}
      </h2>

      {(loading || pendingDebounce) && (
        <progress
          aria-label="What-if simulation progress"
          style={{ inlineSize: '100%', height: 4, marginBottom: 10, accentColor: 'var(--accent)' }}
        />
      )}

      {error && (
        <div className="alert critical" role="alert" data-testid="whatif-panel-error">
          Simulation failed: {error.message || 'Unable to compute counterfactual'}
        </div>
      )}

      <div style={{ marginBottom: 12 }}>
        <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>Pump counterfactual presets</div>
        <div className="btn-row" role="group" aria-label="What-if presets">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className="btn"
              disabled={loading}
              onClick={() => runNow(p.values)}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Primary 4 counterfactual levers */}
      <div className="grid cols-2" style={{ gap: 12 }}>
        <label className="field" htmlFor={loadId}>
          <span>Load change: <strong>{v.load_delta_pct > 0 ? '+' : ''}{v.load_delta_pct}%</strong></span>
          <input
            id={loadId}
            aria-label="Load change"
            aria-valuetext={`${v.load_delta_pct > 0 ? '+' : ''}${v.load_delta_pct} percent`}
            type="range"
            min="-50"
            max="60"
            step="5"
            value={v.load_delta_pct}
            onChange={setNum('load_delta_pct')}
          />
        </label>

        <label className="field" htmlFor={ambId}>
          <span>Ambient change: <strong>{v.ambient_delta_c > 0 ? '+' : ''}{v.ambient_delta_c} °C</strong></span>
          <input
            id={ambId}
            aria-label="Ambient change"
            aria-valuetext={`${v.ambient_delta_c > 0 ? '+' : ''}${v.ambient_delta_c} degrees Celsius`}
            type="range"
            min="-20"
            max="30"
            step="1"
            value={v.ambient_delta_c}
            onChange={setNum('ambient_delta_c')}
          />
        </label>

        <label className="field" htmlFor={dmgId}>
          <span>Extra damage: <strong>+{v.extra_damage_pct}%</strong></span>
          <input
            id={dmgId}
            aria-label="Extra damage"
            aria-valuetext={`plus ${v.extra_damage_pct} percent`}
            type="range"
            min="0"
            max="80"
            step="5"
            value={v.extra_damage_pct}
            onChange={setNum('extra_damage_pct')}
          />
        </label>

        <div className="field" style={{ display: 'grid', gap: 4 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <label htmlFor={repSliderId} style={{ cursor: 'pointer' }}>
              Repair time: <strong>{v.repair_enabled ? `${v.repair_at_h}h` : 'Unscheduled'}</strong>
            </label>
            <label htmlFor={repToggleId} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: '0.78rem', cursor: 'pointer' }}>
              <input
                id={repToggleId}
                type="checkbox"
                aria-label="Schedule repair"
                checked={v.repair_enabled}
                onChange={(e) => {
                  const enabled = e.target.checked;
                  updateAndDebounce((prev) => ({ ...prev, repair_enabled: enabled }));
                }}
              />
              <span>Active</span>
            </label>
          </div>
          <input
            id={repSliderId}
            aria-label="Repair time"
            aria-valuetext={v.repair_enabled ? `${v.repair_at_h} hours` : 'Unscheduled'}
            type="range"
            min="0"
            max="168"
            step="4"
            value={v.repair_at_h}
            onChange={(e) => {
              const hr = Number(e.target.value);
              updateAndDebounce((prev) => ({ ...prev, repair_enabled: true, repair_at_h: hr }));
            }}
          />
        </div>
      </div>

      {/* Target subsystem, sensor stress, and optional maintenance postponement */}
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginTop: 4 }}>
        <label className="field" htmlFor={compId}>
          <span>Target component</span>
          <select id={compId} aria-label="Target component" className="input-text" value={v.component} onChange={setStr('component')}>
            <option value="bearings">Shaft Bearings</option>
            <option value="impeller">Centrifugal Impeller</option>
            <option value="motor">Drive Motor</option>
            <option value="seal">Mechanical Seal</option>
            <option value="casing">Volute Casing</option>
          </select>
        </label>

        <label className="field" htmlFor={faultId}>
          <span>Sensor disruption</span>
          <select id={faultId} aria-label="Sensor disruption" className="input-text" value={v.sensor_fault} onChange={setStr('sensor_fault')}>
            <option value="none">None (Nominal)</option>
            <option value="stuck">Stuck channel</option>
            <option value="dropout">Sensor dropout</option>
            <option value="drift">Sensor drift</option>
          </select>
        </label>

        <label className="field" htmlFor={delayId}>
          <span>Maintenance delay: <strong>{v.delay_maintenance_days} d</strong></span>
          <input
            id={delayId}
            aria-label="Maintenance delay"
            aria-valuetext={`${v.delay_maintenance_days} days`}
            type="range"
            min="0"
            max="14"
            step="1"
            value={v.delay_maintenance_days}
            onChange={setNum('delay_maintenance_days')}
          />
        </label>
      </div>

      <div className="btn-row">
        <button type="button" className="btn primary" disabled={loading} onClick={() => runNow(v)}>
          {loading ? 'Running…' : 'Run simulation'}
        </button>
        <button type="button" className="btn" disabled={loading} onClick={() => runNow(DEFAULTS)}>
          Reset levers
        </button>
      </div>
    </div>
  );
}
