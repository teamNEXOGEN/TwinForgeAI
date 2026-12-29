import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { computePumpHydraulics } from '../utils/pumpMetrics.js';
import HydraulicCurveChart from './HydraulicCurveChart.jsx';
import HealthChart from './HealthChart.jsx';
import AgentTracePanel from './AgentTracePanel.jsx';
import FailureModePanel from './FailureModePanel.jsx';
import EventLog from './EventLog.jsx';
import ReplayControls from './ReplayControls.jsx';
import ScenarioInjector from './ScenarioInjector.jsx';

const TABS = [
  { id: 'models', label: 'Models & Hashes' },
  { id: 'hydraulics', label: 'Hydraulics' },
  { id: 'agents', label: 'Agents' },
  { id: 'logs', label: 'Logs & Modes' },
  { id: 'controls', label: 'Controls & Calibrate' },
];

export default function DiagnosticsDrawer({
  open,
  onClose,
  state,
  healthMeta,
  history = [],
  modes = {},
}) {
  const dialogRef = useRef(null);
  const [tab, setTab] = useState('models');
  const [calBusy, setCalBusy] = useState(false);
  const [calFeedback, setCalFeedback] = useState(null);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open) {
      if (!el.open && typeof el.showModal === 'function') {
        el.showModal();
      }
    } else if (el.open) {
      el.close();
    }
  }, [open]);

  if (!open) return null;

  const t = state?.telemetry || {};
  const exp = state?.expected || {};
  const hyd = computePumpHydraulics(t, exp);

  const engineMode = state?.engine_mode ?? healthMeta?.engine_mode ?? healthMeta?.mode ?? 'unknown';
  const forecasterLoaded = healthMeta?.forecaster_loaded ?? state?.forecaster_loaded ?? null;
  const healthModels = Array.isArray(healthMeta?.models) ? healthMeta.models : [];
  const modelVersions = state?.model_versions || healthMeta?.model_versions || {};
  const versionEntries = Object.entries(modelVersions);

  const handleCalibrate = async () => {
    setCalBusy(true);
    setCalFeedback(null);
    try {
      const res = await api.calibrate({});
      const loadStr = Array.isArray(res?.load_range)
        ? `${Number(res.load_range[0]).toFixed(1)}–${Number(res.load_range[1]).toFixed(1)}% load`
        : 'calibrated envelope';
      setCalFeedback({ ok: true, message: `Calibrated on ${res?.sample_count ?? '–'} samples (${loadStr}).` });
    } catch (e) {
      setCalFeedback({ ok: false, message: e?.message || 'Calibration refused.' });
    } finally {
      setCalBusy(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="judge-dialog"
      aria-label="System Diagnostics Drawer"
      data-testid="diagnostics-drawer"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose?.();
      }}
    >
      <div className="judge-drawer-sheet" style={{ '--drawer-width': 'min(640px, 95dvw)' }}>
        <div className="judge-drawer-head">
          <div>
            <h2 style={{ margin: 0, fontSize: '1.02rem' }}>Diagnostics &amp; Engineering Details</h2>
            <div className="muted" style={{ fontSize: '0.78rem' }}>
              Model versions, SHA-256 hashes, hydraulic duty curve, agent trace, and audit logs
            </div>
          </div>
          <button type="button" className="btn" onClick={onClose} data-testid="close-diagnostics-drawer">
            Close ✕
          </button>
        </div>

        <div className="btn-row" role="tablist" aria-label="Diagnostics sections">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              className={`chip ${tab === item.id ? 'on' : ''}`}
              onClick={() => setTab(item.id)}
              data-testid={`diag-tab-${item.id}`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="judge-drawer-body">
          {tab === 'models' && (
            <div className="card" data-testid="diag-models-panel">
              <h2>
                <span>Model Versions &amp; Artifact Integrity</span>
                <span className="badge info mono">{engineMode}</span>
              </h2>
              <div className="residual-bar mono" style={{ marginBottom: 10 }}>
                <span>Engine: <strong>{engineMode}</strong></span>
                <span>Forecaster: <strong>{forecasterLoaded === true ? 'loaded (CQR)' : forecasterLoaded === false ? 'fallback' : '–'}</strong></span>
                {state?.cycle_ms != null && (
                  <span>Sync cycle: <strong>{Number(state.cycle_ms).toFixed(1)} ms</strong> (target ≤ 1000 ms)</span>
                )}
              </div>

              {healthModels.length > 0 ? (
                <div className="table-wrapper">
                  <table className="compare-table" data-testid="model-hashes-table">
                    <thead>
                      <tr>
                        <th scope="col">Model Artifact</th>
                        <th scope="col">Status</th>
                        <th scope="col">Version</th>
                        <th scope="col">SHA-256 Hash</th>
                      </tr>
                    </thead>
                    <tbody>
                      {healthModels.map((m) => (
                        <tr key={m.name}>
                          <th scope="row" className="mono">{m.name}</th>
                          <td>
                            <span className={`badge ${m.loaded ? 'ok' : 'critical'}`}>
                              {m.loaded ? 'loaded' : 'missing'}
                            </span>
                          </td>
                          <td className="mono">{m.version || '–'}</td>
                          <td className="mono" title={m.sha256 || undefined}>
                            {m.sha256 ? m.sha256.slice(0, 16) : '–'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : versionEntries.length > 0 ? (
                <div className="table-wrapper">
                  <table className="compare-table">
                    <thead>
                      <tr>
                        <th scope="col">Model</th>
                        <th scope="col">Version</th>
                      </tr>
                    </thead>
                    <tbody>
                      {versionEntries.map(([k, v]) => (
                        <tr key={k}>
                          <th scope="row" className="mono">{k}</th>
                          <td className="mono">{String(v)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="muted">No model metadata reported by /api/health.</div>
              )}
            </div>
          )}

          {tab === 'hydraulics' && (
            <div style={{ display: 'grid', gap: 10 }} data-testid="diag-hydraulics-panel">
              <div className="card">
                <h2>Centrifugal Hydraulic Duty Point</h2>
                <div className="duty-strip" style={{ marginBlockStart: 0, paddingBlockStart: 0, borderTop: 'none' }} data-testid="hydraulic-duty-strip">
                  <div className="duty-item">
                    <span className="label">Total Dynamic Head (ΔP)</span>
                    <span className="val">{hyd.deltaP !== null ? `${hyd.deltaP} bar (${hyd.headMeters} m)` : '–'}</span>
                  </div>
                  <div className="duty-item">
                    <span className="label">Flow vs Expected</span>
                    <span className="val">
                      {t.flow_m3h != null ? `${Number(t.flow_m3h).toFixed(1)} m³/h` : '–'}
                      {hyd.flowDeviationPct !== null ? ` (${hyd.flowDeviationPct >= 0 ? '+' : ''}${hyd.flowDeviationPct}%)` : ''}
                    </span>
                  </div>
                  <div className="duty-item">
                    <span className="label">NPSH / Suction Margin</span>
                    <span className="val" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span>{t.suction_pressure_bar != null ? `${Number(t.suction_pressure_bar).toFixed(2)} bar` : '–'}</span>
                      <span className={`badge ${hyd.npshTone}`}>{hyd.npshStatus}</span>
                    </span>
                  </div>
                  <div className="duty-item">
                    <span className="label">Est. Hydraulic Power</span>
                    <span className="val">{hyd.hydraulicPowerKw !== null ? `${hyd.hydraulicPowerKw} kW` : '–'}</span>
                  </div>
                </div>
              </div>
              <HydraulicCurveChart telemetry={t} expected={exp} />
              <HealthChart history={history} />
            </div>
          )}

          {tab === 'agents' && (
            <div data-testid="diag-agents-panel">
              <AgentTracePanel />
            </div>
          )}

          {tab === 'logs' && (
            <div style={{ display: 'grid', gap: 10 }} data-testid="diag-logs-panel">
              <FailureModePanel modes={modes} active={state?.diagnosis?.failure_mode} />
              <EventLog />
            </div>
          )}

          {tab === 'controls' && (
            <div style={{ display: 'grid', gap: 10 }} data-testid="diag-controls-panel">
              <div className="card" style={{ display: 'grid', gap: 8 }}>
                <h2>Replay &amp; Scenario Controls</h2>
                <ReplayControls playing={state?.playing} speed={state?.speed} />
                <ScenarioInjector current={state?.scenario} />
                <div
                  style={{
                    display: 'flex',
                    flexWrap: 'wrap',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    paddingTop: 8,
                    borderTop: '1px solid var(--border)',
                  }}
                  data-testid="calibration-control-row"
                >
                  <div className="muted" style={{ fontSize: '0.8rem' }}>
                    {state?.calibrated && state?.calibration ? (
                      <span>
                        Calibrated · {state.calibration.sample_count} samples
                        {Array.isArray(state.calibration.load_range)
                          ? ` · load ${Number(state.calibration.load_range[0]).toFixed(0)}–${Number(state.calibration.load_range[1]).toFixed(0)}%`
                          : ''}
                        {Array.isArray(state.calibration.ambient_range)
                          ? ` · amb ${Number(state.calibration.ambient_range[0]).toFixed(0)}–${Number(state.calibration.ambient_range[1]).toFixed(0)} °C`
                          : ''}
                      </span>
                    ) : (
                      <span>Asset baseline: Not calibrated (using offline reference)</span>
                    )}
                    {state?.outside_calibrated_envelope && (
                      <div className="warning" style={{ marginTop: 2 }} data-testid="dashboard-outside-envelope-note">
                        Outside calibrated envelope
                        {Array.isArray(state.envelope_warnings) && state.envelope_warnings.length > 0
                          ? `: ${state.envelope_warnings.join('; ')}`
                          : ''}
                      </div>
                    )}
                  </div>
                  <button
                    type="button"
                    className="btn"
                    onClick={handleCalibrate}
                    disabled={calBusy}
                    data-testid="calibrate-asset-btn"
                  >
                    {calBusy ? 'Calibrating…' : 'Calibrate Asset'}
                  </button>
                </div>
                {calFeedback && (
                  <div
                    className={`alert ${calFeedback.ok ? 'normal' : 'warning'}`}
                    role="status"
                    style={{ margin: 0, padding: '6px 10px', fontSize: '0.82rem' }}
                    data-testid="calibrate-feedback"
                  >
                    {calFeedback.message}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </dialog>
  );
}
