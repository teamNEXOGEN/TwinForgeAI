import { useEffect, useId, useMemo, useState } from 'react';
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api.js';
import { useTwin } from '../TwinContext.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayTimeline from '../components/ReplayTimeline.jsx';
import EventLog from '../components/EventLog.jsx';
import HealthChart from '../components/HealthChart.jsx';

export default function Replay() {
  const { state, history } = useTwin();
  const [failures, setFailures] = useState([]);
  const [selectedId, setSelectedId] = useState('historical_failure_replay');
  const [histReplay, setHistReplay] = useState(null);
  const [histLoading, setHistLoading] = useState(false);
  const [histError, setHistError] = useState(null);
  const [scrubIndex, setScrubIndex] = useState(0);
  const [histPlaying, setHistPlaying] = useState(false);
  const [histSpeed, setHistSpeed] = useState(2);
  const [maintHist, setMaintHist] = useState([]);
  const [mode, setMode] = useState('historical');
  const uid = useId();

  useEffect(() => {
    api.getHistoricalFailures?.()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) {
          setFailures(list);
        }
      })
      .catch(() => {});
    api.getMaintenanceHistory?.()
      .then((rows) => Array.isArray(rows) && setMaintHist(rows))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId || typeof api.getHistoricalFailureReplay !== 'function') return undefined;
    let alive = true;
    setHistLoading(true);
    setHistError(null);
    setHistPlaying(false);
    api.getHistoricalFailureReplay(selectedId)
      .then((res) => {
        if (!alive) return;
        setHistReplay(res);
        const pts = res?.points || [];
        const firstInteresting = pts.findIndex((p) => p.earliest_warning);
        setScrubIndex(firstInteresting >= 0 ? firstInteresting : Math.max(0, pts.length - 1));
      })
      .catch((e) => {
        if (alive) setHistError(e?.message || 'Failed to load historical replay');
      })
      .finally(() => {
        if (alive) setHistLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [selectedId]);

  const points = useMemo(() => histReplay?.points || [], [histReplay]);

  // Playback loop for historical scrubber when Play is pressed
  useEffect(() => {
    if (mode !== 'historical' || !histPlaying || points.length <= 1) return undefined;
    const ms = Math.max(60, Math.round(250 / histSpeed));
    const id = setInterval(() => {
      setScrubIndex((prev) => {
        if (prev >= points.length - 1) {
          setHistPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, ms);
    return () => clearInterval(id);
  }, [mode, histPlaying, histSpeed, points.length]);

  const currentPt = points[Math.min(scrubIndex, Math.max(0, points.length - 1))] || null;
  const earliestPt = points.find((p) => p.earliest_warning) || null;
  const thresholdPt = points.find((p) => p.first_threshold_alarm) || null;
  const failurePt = points.find((p) => p.failure_point) || null;

  const chartData = useMemo(
    () =>
      points.map((p) => ({
        hour: p.hours_since_start,
        health_pct: p.health,
        truth_damage_pct: p.truth_damage != null ? Number((p.truth_damage * 100).toFixed(1)) : null,
      })),
    [points],
  );

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Historical &amp; Controlled Replay</h1>
          <div className="page-sub">
            Replay recorded pump failures through TwinForge (without feeding truth), scrub time, and compare earliest twin warning vs fixed SCADA threshold alarms
          </div>
        </div>
        <div className="btn-row" role="tablist" aria-label="Replay source mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'historical'}
            className={`btn ${mode === 'historical' ? 'active' : ''}`}
            onClick={() => setMode('historical')}
            data-testid="replay-mode-historical"
          >
            Historical Failures
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'live'}
            className={`btn ${mode === 'live' ? 'active' : ''}`}
            onClick={() => setMode('live')}
            data-testid="replay-mode-live"
          >
            Live Twin Session
          </button>
        </div>
      </div>

      {mode === 'historical' && (
        <>
          <section className="card" data-testid="historical-failure-selector">
            <h2>
              <span>Select Historical Failure Episode</span>
              {histReplay?.earlier_than_threshold_h != null && (
                <span className="pill normal" data-testid="historical-earlier-pill">
                  <span className="dot" aria-hidden="true" />
                  {histReplay.warned_earlier_callout || `warned ${histReplay.earlier_than_threshold_h} h earlier than the threshold alarm`}
                </span>
              )}
            </h2>

            <div className="grid" style={{ gridTemplateColumns: 'minmax(240px, 360px) 1fr', gap: 12, alignItems: 'end' }}>
              <label className="field" htmlFor={`${uid}-hist-select`}>
                <span>Recorded historical failure</span>
                <select
                  id={`${uid}-hist-select`}
                  className="input-text"
                  value={selectedId}
                  onChange={(e) => setSelectedId(e.target.value)}
                  data-testid="historical-failure-select"
                >
                  {(failures.length > 0
                    ? failures
                    : [
                        { id: 'historical_failure_replay', label: 'Historical Bearing Failure (72h)' },
                        { id: 'bearing_wear', label: 'Bearing Wear Progression (72h)' },
                        { id: 'cavitation', label: 'Impeller Cavitation Sequence (72h)' },
                        { id: 'overheating', label: 'Motor Overheating Sequence (72h)' },
                        { id: 'seal_leakage', label: 'Mechanical Seal Leakage (72h)' },
                        { id: 'multi_fault', label: 'Concurrent Bearing + Overheat (48h)' },
                        { id: 'sudden_fault', label: 'Sudden Step Bearing Fault (48h)' },
                      ]
                  ).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>

              <div className="btn-row">
                {failures.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`btn ${selectedId === item.id ? 'active' : ''}`}
                    onClick={() => setSelectedId(item.id)}
                    data-testid={`historical-btn-${item.id}`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            {histError && <div className="alert critical" role="alert" style={{ marginTop: 10 }}>{histError}</div>}
            {histLoading && <div className="muted" style={{ marginTop: 8 }}>Replaying raw telemetry through TwinForge (predictor sees zero truth)…</div>}

            {histReplay && !histLoading && (
              <div className="kpis" style={{ marginTop: 10 }} data-testid="historical-replay-audit">
                <div className="kpi">
                  <div className="label">Twin Lead Before Failure</div>
                  <div className="value" data-testid="hist-lead-hours">
                    {histReplay.warning_lead_time_h != null ? `${histReplay.warning_lead_time_h} h` : '–'}
                  </div>
                  <div className="sub">actionable target: {histReplay.required_lead_time_h}h</div>
                </div>
                <div className="kpi">
                  <div className="label">Earliest Twin Warning</div>
                  <div className="value" style={{ fontSize: '0.96rem' }} data-testid="hist-earliest-ts">
                    {earliestPt ? `${earliestPt.hours_since_start}h` : '–'}
                  </div>
                  <div className="sub">{histReplay.earliest_warning_timestamp || '–'}</div>
                </div>
                <div className="kpi">
                  <div className="label">Fixed-Threshold Alarm</div>
                  <div className="value" style={{ fontSize: '0.96rem' }} data-testid="hist-threshold-ts">
                    {thresholdPt ? `${thresholdPt.hours_since_start}h` : 'Not breached'}
                  </div>
                  <div className="sub">
                    {histReplay.threshold_alarm_signal
                      ? `${histReplay.threshold_alarm_signal} ≥ ${histReplay.threshold_alarm_limit}`
                      : 'Static SCADA threshold'}
                  </div>
                </div>
                <div className="kpi">
                  <div className="label">Earlier Than Threshold</div>
                  <div className="value" style={{ fontSize: '0.98rem' }} data-testid="hist-earlier-delta">
                    {histReplay.earlier_than_threshold_h != null ? `+${histReplay.earlier_than_threshold_h} h` : '–'}
                  </div>
                  <div className="sub">failure at {failurePt ? `${failurePt.hours_since_start}h` : histReplay.failure_timestamp}</div>
                </div>
              </div>
            )}
          </section>

          {histReplay && points.length > 0 && (
            <>
              <ReplayControls
                title="Historical Failure Scrubber & Playback"
                playing={histPlaying}
                speed={histSpeed}
                onPlayPause={(nextPlay) => {
                  if (nextPlay && scrubIndex >= points.length - 1) setScrubIndex(0);
                  setHistPlaying(nextPlay);
                }}
                onSpeedChange={setHistSpeed}
                onReset={() => {
                  setHistPlaying(false);
                  setScrubIndex(0);
                }}
                onStepPrev={() => {
                  setHistPlaying(false);
                  setScrubIndex((i) => Math.max(0, i - 1));
                }}
                onStepNext={() => {
                  setHistPlaying(false);
                  setScrubIndex((i) => Math.min(points.length - 1, i + 1));
                }}
                scrubber={{
                  index: scrubIndex,
                  max: points.length - 1,
                  currentLabel: currentPt ? `t=${currentPt.hours_since_start}h · health ${currentPt.health}%` : '',
                  onScrub: (nextIdx) => {
                    setHistPlaying(false);
                    setScrubIndex(nextIdx);
                  },
                }}
              />

              <ReplayTimeline
                historicalReplay={histReplay}
                scrubIndex={scrubIndex}
                onSelectIndex={(idx) => {
                  setHistPlaying(false);
                  setScrubIndex(idx);
                }}
              />

              <figure className="card" style={{ margin: 0 }} data-testid="historical-replay-chart">
                <h2>
                  <span>Predicted Component Health vs Ground-Truth Overlay (Evaluation Only)</span>
                  <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>
                    Ground truth overlaid post-prediction; never fed to AI/ML engine
                  </span>
                </h2>
                <ResponsiveContainer width="100%" height={250}>
                  <ComposedChart data={chartData} margin={{ top: 10, right: 20, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke="#263041" strokeDasharray="3 3" />
                    <XAxis dataKey="hour" stroke="#8a94a6" tickFormatter={(h) => `${h}h`} tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} stroke="#8a94a6" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: '#151b24', border: '1px solid #263041' }}
                      labelFormatter={(h) => `Elapsed ${h}h`}
                    />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="health_pct"
                      name="Predicted Health (%)"
                      stroke="#38bdf8"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="truth_damage_pct"
                      name="Truth Damage (%) [Eval Overlay]"
                      stroke="#ef4444"
                      strokeDasharray="5 4"
                      strokeWidth={1.8}
                      dot={false}
                      isAnimationActive={false}
                    />
                    {earliestPt && (
                      <ReferenceLine
                        x={earliestPt.hours_since_start}
                        stroke="#22e5a8"
                        strokeWidth={2}
                        label={{ value: `Earliest Warning (${earliestPt.hours_since_start}h)`, fill: '#22e5a8', fontSize: 10, position: 'insideTopLeft' }}
                      />
                    )}
                    {thresholdPt && (
                      <ReferenceLine
                        x={thresholdPt.hours_since_start}
                        stroke="#f59e0b"
                        strokeWidth={2}
                        label={{ value: `Threshold Alarm (${thresholdPt.hours_since_start}h)`, fill: '#f59e0b', fontSize: 10, position: 'insideTopRight' }}
                      />
                    )}
                    {failurePt && (
                      <ReferenceLine
                        x={failurePt.hours_since_start}
                        stroke="#ef4444"
                        strokeDasharray="4 2"
                        label={{ value: `Failure (${failurePt.hours_since_start}h)`, fill: '#ef4444', fontSize: 10, position: 'insideBottomRight' }}
                      />
                    )}
                    {currentPt && (
                      <ReferenceLine x={currentPt.hours_since_start} stroke="#edf3fa" strokeWidth={1.5} />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </figure>
            </>
          )}
        </>
      )}

      {mode === 'live' && (
        <>
          <ReplayTimeline history={history} />
          <HealthChart history={history} />
          <div className="grid cols-2">
            <div className="grid">
              <ReplayControls playing={state?.playing} speed={state?.speed} />
              <ScenarioInjector current={state?.scenario} />
            </div>
            <div className="grid">
              {maintHist.length > 0 && (
                <div className="card" data-testid="maintenance-history-panel">
                  <h2>Maintenance &amp; Inspection History</h2>
                  <div className="eventlog">
                    {maintHist.map((row, idx) => (
                      <div key={`${row.ts}-${idx}`}>
                        <span className="mono muted">{row.ts}</span> · <strong>{row.component}</strong> — {row.work}
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <EventLog />
            </div>
          </div>
        </>
      )}
    </main>
  );
}
