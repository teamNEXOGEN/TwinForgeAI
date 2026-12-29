import { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useTwin } from '../TwinContext.jsx';
import { api } from '../api.js';
import { ASSET_META, SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';
import ScenarioInjector from './ScenarioInjector.jsx';

function formatTwinClock(rawClock, tick) {
  if (typeof rawClock === 'string' && rawClock.length >= 19) {
    return `${rawClock.slice(0, 10)} ${rawClock.slice(11, 19)} UTC`;
  }
  if (tick !== undefined && tick !== null) return `t=${tick}`;
  return null;
}

function StatusIcon({ kind }) {
  if (kind === 'ok' || kind === 'open' || kind === 'normal') {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true">
        <polyline points="20 6 9 17 4 12" />
      </svg>
    );
  }
  if (kind === 'critical') {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true">
        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
        <line x1="12" y1="9" x2="12" y2="13" />
        <line x1="12" y1="17" x2="12.01" y2="17" />
      </svg>
    );
  }
  if (kind === 'clock') {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <polyline points="12 7 12 12 15 14" />
      </svg>
    );
  }
  if (kind === 'models') {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
        <polygon points="12 2 2 7 12 12 22 7 12 2" />
        <polyline points="2 17 12 22 22 17" />
        <polyline points="2 12 12 17 22 12" />
      </svg>
    );
  }
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <line x1="12" y1="8" x2="12" y2="12" />
      <line x1="12" y1="16" x2="12.01" y2="16" />
    </svg>
  );
}

export function Header({
  presentationMode = false,
  onTogglePresentation,
  onStartTour,
  tourActive = false,
} = {}) {
  const { state, healthMeta: ctxHealth, wsStatus, stale, ageMs } = useTwin();
  const [utcTime, setUtcTime] = useState(() => `${new Date().toISOString().slice(11, 19)} UTC`);
  const [localHealth, setLocalHealth] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [projector, setProjector] = useState(false);

  useEffect(() => {
    const id = setInterval(() => {
      setUtcTime(`${new Date().toISOString().slice(11, 19)} UTC`);
    }, 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (ctxHealth) return undefined;
    let alive = true;
    const poll = () => {
      if (typeof api.health !== 'function') return;
      api.health()
        .then((h) => {
          if (alive && h) setLocalHealth(h);
        })
        .catch(() => {});
    };
    poll();
    const id = setInterval(poll, 15000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [ctxHealth]);

  const toggleProjector = () => {
    setProjector((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle('projector-mode', next);
      return next;
    });
  };

  const healthMeta = ctxHealth || localHealth;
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
  const isDegraded = healthMeta?.status === 'degraded';
  const isFallback = state
    ? Boolean(state.is_fallback || isDegraded || engineMode === 'simulated' || engineMode === 'fallback')
    : Boolean(healthMeta?.is_fallback || isDegraded || (engineMode && engineMode !== 'twinforge'));
  const forecasterLoaded = healthMeta?.forecaster_loaded ?? state?.forecaster_loaded ?? null;
  const modelVersions = state?.model_versions || healthMeta?.model_versions || null;
  const modelEntries = modelVersions && typeof modelVersions === 'object' ? Object.entries(modelVersions) : [];
  const healthModels = Array.isArray(healthMeta?.models) ? healthMeta.models : [];

  let modelsTotal = null;
  let modelsLoaded = null;
  if (healthModels.length > 0) {
    modelsTotal = healthModels.length;
    modelsLoaded = healthModels.filter((m) => m.loaded).length;
  } else if (modelEntries.length > 0) {
    modelsTotal = modelEntries.length;
    if (forecasterLoaded === true && !isFallback) {
      modelsLoaded = modelEntries.length;
    } else if (forecasterLoaded === false) {
      modelsLoaded = modelEntries.filter(([k]) => k !== 'forecaster').length;
    }
  }

  const syncCycleMs = state?.cycle_ms !== undefined && state?.cycle_ms !== null ? Number(state.cycle_ms) : null;
  const syncTargetMs = 1000;
  const syncWithinTarget = syncCycleMs !== null && Number.isFinite(syncCycleMs) ? syncCycleMs <= syncTargetMs : true;

  const twinClockLabel = formatTwinClock(state?.twin_clock ?? healthMeta?.twin_clock, state?.tick);
  const speed = state?.speed ?? healthMeta?.speed ?? null;
  const playing = state?.playing ?? healthMeta?.playing ?? null;

  const isStale = Boolean(stale);
  const isLive = wsStatus === 'open' && !isStale;
  const wsTone = isStale ? 'warning' : (isLive ? 'open' : 'warning');
  const wsLabel = isStale ? 'Stale' : isLive ? 'Live' : 'Reconnecting';
  const wsIconKind = isStale ? 'warning' : isLive ? 'ok' : 'warning';

  const modeLabel = engineMode === 'twinforge'
    ? 'twinforge · AI/ML Engine'
    : engineMode === 'fallback'
      ? 'fallback · Fallback Engine'
      : engineMode === 'simulated'
        ? 'Simulated Engine (fallback)'
        : 'Connecting';
  const engineTone = isFallback ? 'critical' : (engineMode ? 'ok' : 'warning');

  const modelsHoverTitle = healthModels.length > 0
    ? healthModels
        .map((m) => `${m.name}: ${m.loaded ? 'loaded' : 'missing'}${m.version ? ` (${m.version})` : ''}${m.sha256 ? ` sha256:${String(m.sha256).slice(0, 12)}` : ''}`)
        .join('\n')
    : (modelEntries.length > 0
        ? modelEntries.map(([k, v]) => `${k}: ${v}`).join('\n')
        : 'Inspect model versions and SHA-256 hashes in Diagnostics');

  const calMeta = state?.calibration || healthMeta?.calibration || null;
  const isCalibrated = Boolean(state?.calibrated ?? calMeta?.calibrated ?? healthMeta?.calibrated);
  const outsideEnvelope = Boolean(state?.outside_calibrated_envelope);
  const envelopeWarnings = Array.isArray(state?.envelope_warnings) ? state.envelope_warnings : [];
  const calHoverTitle = calMeta
    ? [
        calMeta.calibrated_at ? `Calibrated: ${calMeta.calibrated_at}` : null,
        calMeta.sample_count ? `Samples: ${calMeta.sample_count}` : null,
        Array.isArray(calMeta.load_range)
          ? `Load range: ${Number(calMeta.load_range[0]).toFixed(1)}–${Number(calMeta.load_range[1]).toFixed(1)}%`
          : null,
        Array.isArray(calMeta.ambient_range)
          ? `Ambient range: ${Number(calMeta.ambient_range[0]).toFixed(1)}–${Number(calMeta.ambient_range[1]).toFixed(1)} °C`
          : null,
      ].filter(Boolean).join('\n')
    : 'Asset baseline calibration status';

  return (
    <header className="header tf-scan-grid">
      <div className="header-top-row">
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

        <div className="header-controls">
          {state && (
            <span className="muted" style={{ fontSize: '0.82rem' }}>Scenario: {scenarioText}</span>
          )}
          <div className="injector-wrap dev-only">
            <button
              type="button"
              className="btn"
              style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.78rem' }}
              onClick={() => setDrawerOpen((v) => !v)}
              aria-expanded={drawerOpen}
              data-testid="header-scenario-trigger"
            >
              Scenarios ▾
            </button>
            {drawerOpen && (
              <div className="injector-popover" role="dialog" aria-label="Judge scenario injector">
                <ScenarioInjector current={state?.scenario} showParams onInjected={() => setDrawerOpen(false)} />
              </div>
            )}
          </div>
          {onStartTour && (
            <button
              type="button"
              className={`btn ${tourActive ? 'active' : ''}`}
              style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.78rem' }}
              onClick={onStartTour}
              data-testid="header-tour-trigger"
            >
              Guided Tour (T)
            </button>
          )}
          {onTogglePresentation && (
            <button
              type="button"
              className={`btn ${presentationMode ? 'active' : ''}`}
              style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.78rem' }}
              onClick={onTogglePresentation}
              aria-pressed={presentationMode}
              data-testid="presentation-toggle"
            >
              {presentationMode ? 'Exit Presentation (P)' : 'Presentation (P)'}
            </button>
          )}
          <button
            type="button"
            className={`btn dev-only ${projector ? 'active' : ''}`}
            style={{ minBlockSize: 28, padding: '3px 10px', fontSize: '0.78rem' }}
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
          <span className="muted mono" style={{ fontSize: '0.78rem' }}>{utcTime}</span>
        </div>
      </div>

      {/* Control-room status bar with text + icon + colour for every status */}
      <div className="header-status-bar" data-testid="header-status-bar" style={{ fontSize: '14px' }}>
        <span className={`status-chip ${engineTone}`} data-testid="engine-mode-badge">
          <StatusIcon kind={engineTone} />
          <span>Engine: <strong>{modeLabel}</strong></span>
        </span>

        {modelsTotal !== null && (
          <span
            className={`status-chip ${modelsLoaded === modelsTotal ? 'ok' : 'critical'}`}
            data-testid="models-loaded-badge"
            title={modelsHoverTitle}
          >
            <StatusIcon kind="models" />
            <span>
              Models loaded: <strong>{modelsLoaded !== null ? `${modelsLoaded}/${modelsTotal}` : `–/${modelsTotal}`}</strong>
            </span>
          </span>
        )}

        {forecasterLoaded !== null && (
          <span className={`status-chip ${forecasterLoaded ? 'ok' : 'critical'}`} data-testid="forecaster-loaded-badge">
            <StatusIcon kind={forecasterLoaded ? 'ok' : 'critical'} />
            <span>{forecasterLoaded ? 'forecaster loaded' : 'forecaster fallback'}</span>
          </span>
        )}

        <span className="status-chip info mono" data-testid="twin-clock-badge">
          <StatusIcon kind="clock" />
          <span>
            {twinClockLabel ? `Twin ${twinClockLabel}` : 'Twin clock: –'}
            {speed !== null && speed !== undefined ? ` · ${Number(speed)}×` : ''}
            {playing === false ? ' (Paused)' : ''}
          </span>
        </span>

        {state && (
          <span className={`status-chip ${sensorFeedTone}`} data-testid="global-sensor-badge">
            <StatusIcon kind={sensorFeedTone} />
            <span>{sensorFeedLabel}</span>
          </span>
        )}

        <span
          className={`status-chip ${isCalibrated ? 'ok' : 'warning'}`}
          data-testid="calibration-badge"
          title={calHoverTitle || undefined}
        >
          <StatusIcon kind={isCalibrated ? 'ok' : 'warning'} />
          <span>{isCalibrated ? 'Calibrated' : 'Not calibrated'}</span>
        </span>

        {outsideEnvelope && (
          <span
            className="status-chip critical"
            data-testid="outside-envelope-badge"
            title={envelopeWarnings.join('\n') || 'Live load or ambient temperature is outside the calibrated operating envelope'}
          >
            <StatusIcon kind="critical" />
            <span>Outside calibrated envelope</span>
          </span>
        )}

        {syncCycleMs !== null && Number.isFinite(syncCycleMs) && (
          <span
            className={`status-chip ${syncWithinTarget ? 'ok' : 'critical'} mono`}
            data-testid="sync-cycle-badge"
            title={`Backend ingest + inference sync cycle time (${syncCycleMs.toFixed(1)} ms) checked against the ${syncTargetMs} ms NFR sync target`}
          >
            <StatusIcon kind={syncWithinTarget ? 'ok' : 'critical'} />
            <span>
              Sync cycle: <strong>{syncCycleMs.toFixed(1)} ms</strong> / {syncTargetMs} ms target ({syncWithinTarget ? 'OK' : 'OVER'})
            </span>
          </span>
        )}

        <span
          className={`status-chip ${wsTone}`}
          data-testid="ws-pill"
          title={isStale && ageMs !== null && ageMs !== undefined ? `Data stale for ${Math.round(ageMs / 1000)} s` : undefined}
        >
          <StatusIcon kind={wsIconKind} />
          <span>Link: <strong>{wsLabel}</strong></span>
        </span>
      </div>
    </header>
  );
}

export default Header;
