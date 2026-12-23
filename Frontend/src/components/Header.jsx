import { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useTwin } from '../TwinContext.jsx';
import { api } from '../api.js';
import { ASSET_META, SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';
import ScenarioInjector from './ScenarioInjector.jsx';
import ThemeToggle from './ThemeToggle';

function formatTwinClock(rawClock, tick) {
  if (typeof rawClock === 'string' && rawClock.length >= 19) {
    return `${rawClock.slice(0, 10)} ${rawClock.slice(11, 19)} UTC`;
  }
  if (tick !== undefined && tick !== null) return `t=${tick}`;
  return null;
}

export function Header() {
  const { state, wsStatus, stale, ageMs } = useTwin();
  const [utcTime, setUtcTime] = useState(() => `${new Date().toISOString().slice(11, 19)} UTC`);
  const [healthMeta, setHealthMeta] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [projector, setProjector] = useState(false);

  useEffect(() => {
    const id = setInterval(() => {
      setUtcTime(`${new Date().toISOString().slice(11, 19)} UTC`);
    }, 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    let alive = true;
    const poll = () => {
      if (typeof api.health !== 'function') return;
      api.health()
        .then((h) => {
          if (alive && h) setHealthMeta(h);
        })
        .catch(() => {});
    };
    poll();
    const id = setInterval(poll, 15000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const toggleProjector = () => {
    setProjector((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle('projector-mode', next);
      return next;
    });
  };

  const link = ({ isActive }) => (isActive ? 'active' : '');
  const tripped = state?.pump_state === 'tripped';
  const statusKey = state?.status || 'normal';
  const scenarioText = state ? (SCENARIO_LABELS[state.scenario] || state.scenario) : 'Normal operation';
  const qMap = { ...(state?.quality || {}), ...(state?.quality_extra || {}) };
  const badSensors = Object.entries(qMap).filter(([, q]) => q && q !== 'ok');
  const sensorFeedLabel = badSensors.length === 0 ? 'Sensors: Nominal' : `Sensors: ${badSensors.length} ${badSensors[0][1]}`;
  const sensorFeedTone = badSensors.length === 0 ? 'ok' : 'warning';

  // Prefer per-tick state metadata so fallback transitions appear within a single tick.
  const engineMode = state?.engine_mode ?? healthMeta?.engine_mode ?? healthMeta?.mode ?? null;
  const isFallback = state
    ? Boolean(state.is_fallback || engineMode === 'simulated' || engineMode === 'fallback')
    : Boolean(healthMeta?.is_fallback || (engineMode && engineMode !== 'twinforge'));
  const forecasterLoaded = state?.forecaster_loaded ?? healthMeta?.forecaster_loaded ?? null;
  const modelVersions = state?.model_versions || healthMeta?.model_versions || null;
  const modelEntries = modelVersions && typeof modelVersions === 'object' ? Object.entries(modelVersions) : [];
  const twinClockLabel = formatTwinClock(state?.twin_clock ?? healthMeta?.twin_clock, state?.tick);
  const speed = state?.speed ?? healthMeta?.speed ?? 1;
  const playing = state?.playing ?? healthMeta?.playing ?? true;

  const isStale = Boolean(stale);
  const isLive = wsStatus === 'open' && !isStale;
  const wsTone = isStale ? 'warning' : wsStatus;
  const wsLabel = isStale ? 'Stale' : isLive ? 'Live' : wsStatus;

  const modeLabel = engineMode === 'twinforge'
    ? 'AI/ML Engine'
    : engineMode === 'fallback'
      ? 'Fallback Engine'
      : 'Simulated Engine';

  return (
    <header className="header tf-scan-grid">
      <div className="brand">
        <img src="/logo_twinforgeai.svg" alt="" width="28" height="28" />
        <div>
          <div>TwinForgeAI</div>
          <div className="brand-sub">{ASSET_META.name} · {ASSET_META.id}</div>
        </div>
      </div>

      <nav className="nav" aria-label="Main">
        <NavLink to="/" end className={link}>Dashboard</NavLink>
        <NavLink to="/whatif" className={link}>What-If</NavLink>
        <NavLink to="/evaluation" className={link}>Evaluation</NavLink>
        <NavLink to="/replay" className={link}>Replay</NavLink>
      </nav>

      <div className="spacer" />

      <div className="header-meta">
        {(engineMode || forecasterLoaded !== null || modelEntries.length > 0) && (
          <div className="engine-meta-group" data-testid="engine-model-meta">
            {engineMode && (
              <span className={`badge ${isFallback ? 'critical' : 'ok'}`} data-testid="engine-mode-badge">
                {modeLabel}
              </span>
            )}
            {modelEntries.length > 0 && (
              <span className="muted mono" style={{ fontSize: '0.72rem' }} data-testid="model-versions-badge">
                {modelEntries.map(([k, v]) => `${k}:${v}`).join(' · ')}
              </span>
            )}
            {forecasterLoaded !== null && (
              <span className={`badge ${forecasterLoaded ? 'ok' : 'critical'}`} data-testid="forecaster-loaded-badge">
                {forecasterLoaded ? 'forecaster loaded' : 'forecaster fallback'}
              </span>
            )}
          </div>
        )}
        {state && (
          <span className="badge ok mono" style={{ fontSize: '0.72rem', color: 'var(--text)' }} data-testid="twin-clock-badge">
            {twinClockLabel ? `Twin ${twinClockLabel}` : `t=${state.tick}`} · {Number(speed)}×{!playing ? ' (Paused)' : ''}
          </span>
        )}
        {state && (
          <span className={`badge ${sensorFeedTone}`} data-testid="global-sensor-badge">
            {sensorFeedLabel}
          </span>
        )}
        {state && state.cycle_ms !== undefined && (
          <span className="muted mono" style={{ fontSize: '0.75rem' }} title="Backend inference cycle time">
            {Number(state.cycle_ms).toFixed(1)} ms
          </span>
        )}
        {state && <span className="muted">Scenario: {scenarioText}</span>}
        <div className="injector-wrap">
          <button
            type="button"
            className="btn"
            style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.76rem' }}
            onClick={() => setDrawerOpen((v) => !v)}
            aria-expanded={drawerOpen}
            data-testid="header-scenario-trigger"
          >
            Scenarios ▾
          </button>
          {drawerOpen && (
            <div className="injector-popover" role="dialog" aria-label="Judge scenario injector">
              <ScenarioInjector current={state?.scenario} onInjected={() => setDrawerOpen(false)} />
            </div>
          )}
        </div>
        <button
          type="button"
          className={`btn ${projector ? 'active' : ''}`}
          style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.76rem' }}
          onClick={toggleProjector}
          aria-pressed={projector}
          data-testid="projector-toggle"
        >
          {projector ? 'Standard Contrast' : 'High Contrast'}
        </button>
        {state && (
          <span className={`pill ${statusKey}`} data-testid="status-pill">
            <span className="dot" aria-hidden="true" />
            {tripped ? (state.trip?.kind === 'shutdown' ? 'Shut down · pump stopped' : 'Tripped · pump stopped') : STATUS_LABELS[statusKey] || statusKey}
          </span>
        )}
        <span
          className={`pill ${wsTone}`}
          data-testid="ws-pill"
          title={isStale ? `Data stale for ${Math.round((ageMs || 0) / 1000)} s` : undefined}
        >
          <span className="dot" aria-hidden="true" />
          {wsLabel}
        </span>
        <span className="muted mono" style={{ fontSize: '0.76rem' }}>{utcTime}</span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        <span className="status-pill">
          <span className="status-dot" />
          Live Twin
        </span>
        <ThemeToggle />
      </div>
    </header>
  );
}

export default Header;
