// Mock backend for TwinForgeAI frontend development (port 8000).
// Implements the API contract the frontend ASSUMES. Reconcile with docs api_contract.md.
import http from 'node:http';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
// mock/ is a sibling of frontend/, so `ws` (a frontend devDependency) is not on this
// file's resolution path. Resolve it from the frontend folder (either capitalisation).
const frontendDir = ['frontend', 'Frontend'].map((d) => path.join(here, '..', d)).find((d) => fs.existsSync(path.join(d, 'package.json')));
const { WebSocketServer } = createRequire(path.join(frontendDir || here, 'package.json'))('ws');
const load = (f) => JSON.parse(fs.readFileSync(path.join(here, f), 'utf8'));
const FAILURE_MODES = load('mock_failure_modes.json');
const WHATIF = load('mock_whatif.json');
const PORT = process.env.PORT || 8000;

const SCENARIOS = ['normal_operation', 'high_load_normal', 'bearing_wear', 'cavitation', 'overheating', 'seal_leakage', 'sensor_stuck'];
const FAULT_COMPONENT = { bearing_wear: 'bearings', cavitation: 'impeller', overheating: 'motor', seal_leakage: 'seal' };
const COMPONENTS = [
  ['motor', 'Motor'], ['bearings', 'Bearings'], ['impeller', 'Impeller'], ['seal', 'Mechanical seal'], ['casing', 'Casing / volute'],
];

const sim = { scenario: 'normal_operation', tick: 0, playing: true, speed: 1, approval: null, events: [], pendingFaultStart: 0 };
const history = [];
// Ground truth lives in a SEPARATE store (never in twin state): evaluation-only, mirrors data/truth/.
const evalSeries = [];

const rnd = (s) => (Math.random() - 0.5) * 2 * s;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function addEvent(level, msg) {
  sim.events.unshift({ ts: Date.now(), level, message: msg });
  sim.events = sim.events.slice(0, 100);
}

function step() {
  sim.tick += 1;
  const t = sim.tick;
  const sc = sim.scenario;
  const p = clamp((t - sim.pendingFaultStart) / 90, 0, 1); // fault progress 0..1 over 90 ticks
  const heavy = sc === 'high_load_normal';
  const load = heavy ? 92 + rnd(2) : 60 + 8 * Math.sin(t / 25) + rnd(1.5);
  const ambient = 28 + 4 * Math.sin(t / 60);
  // Healthy physics-flavoured model: load drives temp, current, flow.
  const exp = {
    vibration_mm_s: 1.6 + load * 0.008,
    bearing_temp_c: 40 + load * 0.3 + (ambient - 28) * 0.5,
    motor_current_a: 15 + load * 0.43,
    discharge_pressure_bar: 5.6 - load * 0.006,
    suction_pressure_bar: 1.7,
    flow_m3h: 40 + load * 1.3,
  };
  const m = {};
  for (const k of Object.keys(exp)) m[k] = exp[k] + rnd(exp[k] * 0.01);
  const fault = FAULT_COMPONENT[sc];
  if (sc === 'bearing_wear') { m.vibration_mm_s += 5.5 * p; m.bearing_temp_c += 14 * p; }
  if (sc === 'cavitation') { m.suction_pressure_bar -= 0.9 * p; m.vibration_mm_s += 3.5 * p + rnd(1.5 * p); m.flow_m3h -= 18 * p + rnd(8 * p); }
  if (sc === 'overheating') { m.bearing_temp_c += 24 * p; m.motor_current_a += 9 * p; }
  if (sc === 'seal_leakage') { m.discharge_pressure_bar -= 1.2 * p; m.flow_m3h -= 14 * p; }
  const quality = Object.fromEntries(Object.keys(exp).map((k) => [k, 'ok']));
  if (sc === 'sensor_stuck') {
    const prev = history.length ? history[history.length - 1].telemetry.vibration_mm_s : m.vibration_mm_s;
    m.vibration_mm_s = prev; quality.vibration_mm_s = 'stuck';
  }
  // Residual-based anomaly score (normalised deviation from load-conditioned expectation).
  const keys = ['vibration_mm_s', 'bearing_temp_c', 'motor_current_a', 'discharge_pressure_bar', 'suction_pressure_bar', 'flow_m3h'];
  const z = keys.map((k) => Math.abs(m[k] - exp[k]) / (exp[k] * 0.06));
  const anomaly = clamp(Math.sqrt(z.reduce((a, b) => a + b * b, 0) / keys.length) / 3, 0, 1);
  const risk = fault ? clamp(p * p * 1.05, 0, 1) : 0.02 + anomaly * 0.05;
  const health = clamp(1 - risk * 0.95, 0, 1);
  const rulMid = Math.max(2, 1200 * (1 - p) ** 1.5);
  const status = risk > 0.7 ? 'critical' : risk > 0.3 ? 'warning' : 'normal';

  const components = COMPONENTS.map(([id, name]) => {
    const h = id === fault ? clamp(1 - p * 0.95, 0, 1) : clamp(0.97 - (id === 'casing' ? 0.01 : 0.02) + rnd(0.004), 0, 1);
    return { id, name, health: +h.toFixed(3), status: h < 0.35 ? 'critical' : h < 0.7 ? 'warning' : 'normal', risk: +(1 - h).toFixed(3) };
  });
  let diagnosis = null;
  if (fault && p > 0.12) {
    const fm = FAILURE_MODES[sc];
    diagnosis = { component: fault, failure_mode: sc, label: fm.label, confidence: +clamp(0.5 + p * 0.45, 0, 0.97).toFixed(2), sensor_fault: false, evidence: fm.signature };
  } else if (sc === 'sensor_stuck') {
    diagnosis = { component: null, failure_mode: 'sensor_stuck', label: 'Sensor fault: vibration sensor stuck', confidence: 0.9, sensor_fault: true, evidence: ['vibration_mm_s flat-lined while load varies'] };
  }
  const alerts = [];
  if (status !== 'normal' && fault) alerts.push({ id: `${sc}-${status}`, level: status, message: `${FAILURE_MODES[sc].label} developing in ${fault}`, ts: Date.now() });
  if (sc === 'sensor_stuck') alerts.push({ id: 'ss', level: 'warning', message: 'Vibration sensor appears stuck (sensor fault, not pump fault)', ts: Date.now() });

  const state = {
    ts: Date.now(), tick: t, scenario: sc, status, health_score: +health.toFixed(3), anomaly_score: +anomaly.toFixed(3), risk: +risk.toFixed(3),
    rul_hours: { p10: +(rulMid * 0.7).toFixed(1), p50: +rulMid.toFixed(1), p90: +(rulMid * 1.3).toFixed(1) },
    telemetry: { ...Object.fromEntries(Object.entries(m).map(([k, v]) => [k, +v.toFixed(3)])), speed_rpm: 2900, ambient_temp_c: +ambient.toFixed(1), load_pct: +load.toFixed(1) },
    expected: Object.fromEntries(Object.entries(exp).map(([k, v]) => [k, +v.toFixed(3)])),
    quality, components, diagnosis, alerts, playing: sim.playing, speed: sim.speed,
  };
  history.push(state);
  if (history.length > 600) history.shift();
  const truthRul = fault ? 1200 * (1 - p) ** 1.5 : 1200;
  evalSeries.push({ tick: t, scenario: sc, truth_rul: +Math.max(2, truthRul).toFixed(1), predicted_p50: state.rul_hours.p50, predicted_p10: state.rul_hours.p10, predicted_p90: state.rul_hours.p90 });
  if (evalSeries.length > 600) evalSeries.shift();
  return state;
}

let current = step();
let timer;
function schedule() {
  clearInterval(timer);
  timer = setInterval(() => {
    if (!sim.playing) return;
    current = step();
    const msg = JSON.stringify({ type: 'state', data: current });
    for (const c of wss.clients) if (c.readyState === 1) c.send(msg);
  }, 1000 / sim.speed);
}

const send = (res, code, body) => {
  res.writeHead(code, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' });
  res.end(JSON.stringify(body));
};
const readBody = (req) => new Promise((resolve) => { let d = ''; req.on('data', (c) => (d += c)); req.on('end', () => { try { resolve(d ? JSON.parse(d) : {}); } catch { resolve({}); } }); });

function whatIf(b) {
  const base = WHATIF.baseline;
  const load = Number(b.load_delta_pct || 0), amb = Number(b.ambient_delta_c || 0), delay = Number(b.delay_maintenance_days || 0);
  const wear = 1 + Math.max(0, load) * 0.012 + Math.max(0, amb) * 0.008;
  const rul = Math.max(1, base.rul_hours / wear - delay * 24 * 0.35);
  const risk = clamp(base.risk * wear + delay * 0.025, 0, 1);
  // Scale from the baseline by the CHANGE in risk, so zero-lever runs equal the baseline exactly.
  const downtime = base.downtime_hours * (1 + (risk - base.risk) * 2.5);
  const cost = base.cost_usd * (1 + (risk - base.risk) * 3);
  const rec = risk > 0.6 ? 'Schedule bearing replacement immediately' : risk > 0.35 ? 'Schedule maintenance within 72 hours' : 'Continue monitoring';
  return {
    inputs: { load_delta_pct: load, ambient_delta_c: amb, delay_maintenance_days: delay },
    baseline: base,
    result: { rul_hours: +rul.toFixed(1), risk: +risk.toFixed(3), downtime_hours: +downtime.toFixed(1), cost_usd: Math.round(cost) },
    recommendation: rec,
    factors: [{ name: 'Operating load', weight: +(load * 0.012).toFixed(3) }, { name: 'Ambient temperature', weight: +(amb * 0.008).toFixed(3) }, { name: 'Maintenance delay', weight: +(delay * 0.025).toFixed(3) }],
    trajectory: Array.from({ length: 15 }, (_, i) => ({ day: i, baseline_risk: +clamp(base.risk + i * 0.012, 0, 1).toFixed(3), scenario_risk: +clamp(base.risk * wear + i * (0.012 + load * 0.0006), 0, 1).toFixed(3) })),
  };
}

function recommendation() {
  const s = current;
  const urgent = s.status === 'critical', warn = s.status === 'warning';
  const comp = s.diagnosis?.component;
  return {
    action: urgent ? `Stop and service ${comp || 'pump'} now` : warn ? `Schedule ${comp || 'inspection'} maintenance within 72h` : 'Continue normal operation',
    urgency: s.status, component: comp || null, confidence: s.diagnosis?.confidence ?? 0.9, approval: sim.approval,
    explanation: s.diagnosis ? [`Diagnosis: ${s.diagnosis.label}`, ...s.diagnosis.evidence, `Estimated RUL ${s.rul_hours.p50} h (P10 ${s.rul_hours.p10}, P90 ${s.rul_hours.p90})`] : ['All signals within load-conditioned expectation.'],
    cost_if_ignored_usd: urgent ? 18000 : warn ? 9000 : 0,
  };
}

const server = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') return send(res, 204, {});
  const url = new URL(req.url, 'http://x');
  const p = url.pathname;
  try {
    if (p === '/api/health') return send(res, 200, { status: 'ok', mode: 'mock' });
    if (p === '/api/state') return send(res, 200, current);
    if (p === '/api/components') return send(res, 200, current.components);
    if (p === '/api/telemetry') return send(res, 200, history.slice(-Number(url.searchParams.get('limit') || 120)));
    if (p === '/api/forecast') return send(res, 200, { rul_hours: current.rul_hours, risk: current.risk, series: history.slice(-120).map((h) => ({ tick: h.tick, risk: h.risk, rul_p50: h.rul_hours.p50, rul_p10: h.rul_hours.p10, rul_p90: h.rul_hours.p90 })) });
    if (p === '/api/recommendation') return send(res, 200, recommendation());
    if (p === '/api/evaluation/rul-vs-truth') {
      const rows = evalSeries.slice(-300);
      const err = rows.map((r) => Math.abs(r.predicted_p50 - r.truth_rul));
      const inBand = rows.filter((r) => r.truth_rul >= r.predicted_p10 && r.truth_rul <= r.predicted_p90).length;
      return send(res, 200, { series: rows, summary: { mae_h: rows.length ? +(err.reduce((a, b) => a + b, 0) / rows.length).toFixed(1) : null, coverage: rows.length ? +(inBand / rows.length).toFixed(3) : null, n: rows.length }, note: 'Ground truth is used for evaluation only, never fed to the predictor.' });
    }
    if (p === '/api/graph') return send(res, 200, {
      nodes: [{ id: 'motor', label: 'Motor' }, { id: 'bearings', label: 'Bearings' }, { id: 'impeller', label: 'Impeller' }, { id: 'seal', label: 'Mech. seal' }, { id: 'casing', label: 'Casing / volute' }],
      edges: [{ from: 'motor', to: 'bearings', label: 'torque' }, { from: 'bearings', to: 'impeller', label: 'shaft' }, { from: 'impeller', to: 'casing', label: 'flow' }, { from: 'seal', to: 'casing', label: 'sealing' }, { from: 'bearings', to: 'seal', label: 'alignment' }],
    });
    if (p === '/api/failure-modes') return send(res, 200, FAILURE_MODES);
    if (p === '/api/events') return send(res, 200, sim.events);
    if (p === '/api/scenarios' && req.method === 'GET') return send(res, 200, SCENARIOS);
    if (p === '/api/metrics') return send(res, 200, { precision: 0.94, recall: 0.91, f1: 0.925, false_alarm_rate: 0.02, detection_latency_s: 14, rul_mae_h: 38, warning_lead_time_h: 96, api_p95_ms: 22, note: 'MOCK values for UI development only' });
    if (p === '/api/whatif' && req.method === 'POST') return send(res, 200, whatIf(await readBody(req)));
    if (p === '/api/scenarios/inject' && req.method === 'POST') {
      const b = await readBody(req);
      if (!SCENARIOS.includes(b.scenario)) return send(res, 400, { error: 'unknown scenario' });
      sim.scenario = b.scenario; sim.pendingFaultStart = sim.tick; sim.approval = null;
      addEvent('info', `Scenario injected: ${b.scenario}`);
      current = step();
      return send(res, 200, { ok: true, scenario: b.scenario });
    }
    if (p.startsWith('/api/replay/') && req.method === 'POST') {
      const b = await readBody(req);
      const a = p.split('/').pop();
      if (a === 'play') sim.playing = true;
      else if (a === 'pause') sim.playing = false;
      else if (a === 'speed') { sim.speed = clamp(Number(b.speed) || 1, 0.25, 10); schedule(); }
      else if (a === 'reset') { sim.tick = 0; sim.scenario = 'normal_operation'; sim.pendingFaultStart = 0; history.length = 0; evalSeries.length = 0; current = step(); }
      else return send(res, 404, { error: 'unknown replay action' });
      return send(res, 200, { ok: true, playing: sim.playing, speed: sim.speed });
    }
    if (p === '/api/approval' && req.method === 'POST') {
      const b = await readBody(req);
      if (!['approve', 'reject', 'modify'].includes(b.decision)) return send(res, 400, { error: 'invalid decision' });
      sim.approval = { decision: b.decision, ts: Date.now(), note: b.note || '' };
      addEvent('info', `Engineer ${b.decision}d the recommendation`.replace('modifyd', 'modified'));
      return send(res, 200, sim.approval);
    }
    return send(res, 404, { error: 'not found' });
  } catch (e) { return send(res, 500, { error: String(e) }); }
});

const wss = new WebSocketServer({ noServer: true });
server.on('upgrade', (req, socket, head) => {
  if (req.url.startsWith('/ws/state')) wss.handleUpgrade(req, socket, head, (ws) => { ws.send(JSON.stringify({ type: 'state', data: current })); });
  else socket.destroy();
});
schedule();
server.listen(PORT, () => console.log(`[mock] TwinForgeAI mock backend on http://localhost:${PORT}`));
