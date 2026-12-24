/**
 * Standalone zero-dependency mock API + WebSocket server for TwinForgeAI.
 * Serves the full Frontend contract (TwinState + WS /ws/state) AND keeps
 * compatibility with scripts/smoke_test.py & scripts/load_test.py.
 *
 * Run: node mock/mock_server.js
 */

const crypto = require("node:crypto");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");

const HOST = process.env.MOCK_HOST || "127.0.0.1";
const PORT = Number(process.env.MOCK_PORT || 8000);
const MOCK_DIR = __dirname;

function readJson(filename) {
  return JSON.parse(fs.readFileSync(path.join(MOCK_DIR, filename), "utf8"));
}

const initialStateTemplate = readJson("mock_state.json");
const whatifTemplate = readJson("mock_whatif.json");
const failureModesRaw = readJson("mock_failure_modes.json");

const SCENARIOS = [
  "normal_operation",
  "high_load_normal",
  "bearing_wear",
  "cavitation",
  "overheating",
  "seal_leakage",
  "sensor_stuck",
];

const FAULT_COMPONENT = {
  bearing_wear: "bearings",
  cavitation: "impeller",
  overheating: "motor",
  seal_leakage: "seal",
};

const COMPONENT_DEFS = [
  ["motor", "Motor"],
  ["bearings", "Bearings"],
  ["impeller", "Impeller"],
  ["seal", "Mechanical seal"],
  ["casing", "Casing / volute"],
];

const FRONTEND_FAILURE_MODES = {
  bearing_wear: {
    label: "Bearing wear",
    component: "bearings",
    signature: ["vibration_mm_s rises", "bearing_temp_c rises slowly"],
  },
  cavitation: {
    label: "Cavitation",
    component: "impeller",
    signature: ["suction_pressure_bar drops", "vibration_mm_s noisy", "flow_m3h unstable"],
  },
  overheating: {
    label: "Motor overheating",
    component: "motor",
    signature: ["bearing_temp_c rises", "motor_current_a rises"],
  },
  seal_leakage: {
    label: "Seal leakage",
    component: "seal",
    signature: ["discharge_pressure_bar sags", "flow_m3h slowly drops"],
  },
};

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const rnd = (s) => (Math.random() - 0.5) * 2 * s;

let sim = {
  scenario: "normal_operation",
  tick: 0,
  playing: true,
  speed: 1,
  pendingFaultStart: 0,
  approval: null,
  lastTimestamp: null,
};

let legacyState = JSON.parse(JSON.stringify(initialStateTemplate));
let history = [];
let evalSeries = [];
let events = [];

function addEvent(level, message) {
  events.unshift({ ts: Date.now(), level, message });
  events = events.slice(0, 100);
}

function stepTwin() {
  sim.tick += 1;
  const t = sim.tick;
  const sc = sim.scenario;
  const fault = FAULT_COMPONENT[sc];
  const p = fault ? clamp((t - sim.pendingFaultStart) / 90, 0, 1) : 0;
  const heavy = sc === "high_load_normal";
  const load = heavy ? 92 + rnd(2) : 60 + 8 * Math.sin(t / 25) + rnd(1.5);
  const ambient = 28 + 4 * Math.sin(t / 60);

  const exp = {
    vibration_mm_s: 1.6 + load * 0.008,
    bearing_temp_c: 40 + load * 0.3 + (ambient - 28) * 0.5,
    motor_current_a: 15 + load * 0.43,
    discharge_pressure_bar: 5.6 - load * 0.006,
    suction_pressure_bar: 1.7,
    flow_m3h: 40 + load * 1.3,
    speed_rpm: 2900,
  };

  const m = {};
  for (const k of Object.keys(exp)) {
    m[k] = exp[k] + rnd(exp[k] * 0.01);
  }
  if (sc === "bearing_wear") {
    m.vibration_mm_s += 5.5 * p;
    m.bearing_temp_c += 14 * p;
  }
  if (sc === "cavitation") {
    m.suction_pressure_bar -= 0.9 * p;
    m.vibration_mm_s += 3.5 * p + rnd(1.5 * p);
    m.flow_m3h -= 18 * p + rnd(8 * p);
  }
  if (sc === "overheating") {
    m.bearing_temp_c += 24 * p;
    m.motor_current_a += 9 * p;
  }
  if (sc === "seal_leakage") {
    m.discharge_pressure_bar -= 1.2 * p;
    m.flow_m3h -= 14 * p;
  }

  const quality = Object.fromEntries(Object.keys(exp).map((k) => [k, "ok"]));
  if (sc === "sensor_stuck" || sc === "sensor_fault") {
    const prev = history.length ? history[history.length - 1].telemetry.vibration_mm_s : m.vibration_mm_s;
    m.vibration_mm_s = prev;
    quality.vibration_mm_s = "stuck";
  }

  const keys = ["vibration_mm_s", "bearing_temp_c", "motor_current_a", "discharge_pressure_bar", "suction_pressure_bar", "flow_m3h"];
  const z = keys.map((k) => Math.abs(m[k] - exp[k]) / (exp[k] * 0.06));
  const anomaly = clamp(Math.sqrt(z.reduce((a, b) => a + b * b, 0) / keys.length) / 3, 0, 1);
  const risk = fault ? clamp(p * p * 1.05, 0, 1) : 0.02 + anomaly * 0.05;
  const health = clamp(1 - risk * 0.95, 0, 1);
  const rulMid = Math.max(2, 1200 * (1 - p) ** 1.5);
  const status = risk > 0.7 ? "critical" : risk > 0.3 ? "warning" : "normal";

  const components = COMPONENT_DEFS.map(([id, name]) => {
    const h = id === fault ? clamp(1 - p * 0.95, 0, 1) : clamp(0.97 - (id === "casing" ? 0.01 : 0.02) + rnd(0.004), 0, 1);
    return {
      id,
      name,
      health: +h.toFixed(3),
      status: h < 0.35 ? "critical" : h < 0.7 ? "warning" : "normal",
      risk: +(1 - h).toFixed(3),
    };
  });

  let diagnosis = null;
  if (fault && p > 0.12) {
    const fm = FRONTEND_FAILURE_MODES[sc];
    diagnosis = {
      component: fault,
      failure_mode: sc,
      label: fm.label,
      confidence: +clamp(0.5 + p * 0.45, 0, 0.97).toFixed(2),
      sensor_fault: false,
      evidence: fm.signature,
    };
  } else if (sc === "sensor_stuck" || sc === "sensor_fault") {
    diagnosis = {
      component: null,
      failure_mode: "sensor_stuck",
      label: "Sensor fault: vibration sensor stuck",
      confidence: 0.9,
      sensor_fault: true,
      evidence: ["vibration_mm_s flat-lined while load varies"],
    };
  }

  const alerts = [];
  if (status !== "normal" && fault) {
    alerts.push({
      id: `${sc}-${status}`,
      level: status,
      message: `${FRONTEND_FAILURE_MODES[sc].label} developing in ${fault}`,
      ts: Date.now(),
    });
  }
  if (sc === "sensor_stuck" || sc === "sensor_fault") {
    alerts.push({
      id: "ss",
      level: "warning",
      message: "Vibration sensor appears stuck (sensor fault, not pump fault)",
      ts: Date.now(),
    });
  }

  const twin = {
    ts: Date.now(),
    tick: t,
    scenario: sc,
    status,
    health_score: +health.toFixed(3),
    anomaly_score: +anomaly.toFixed(3),
    risk: +risk.toFixed(3),
    rul_hours: {
      p10: +(rulMid * 0.7).toFixed(1),
      p50: +rulMid.toFixed(1),
      p90: +(rulMid * 1.3).toFixed(1),
    },
    telemetry: {
      ...Object.fromEntries(Object.entries(m).map(([k, v]) => [k, +v.toFixed(3)])),
      ambient_temp_c: +ambient.toFixed(1),
      load_pct: +load.toFixed(1),
    },
    expected: Object.fromEntries(Object.entries(exp).map(([k, v]) => [k, +v.toFixed(3)])),
    quality,
    components,
    diagnosis,
    alerts,
    cycle_ms: 4.2,
    playing: sim.playing,
    speed: sim.speed,
  };

  history.push(twin);
  if (history.length > 600) history.shift();
  const truthRul = fault ? 1200 * (1 - p) ** 1.5 : 1200;
  evalSeries.push({
    tick: t,
    scenario: sc,
    truth_rul: +Math.max(2, truthRul).toFixed(1),
    predicted_p50: twin.rul_hours.p50,
    predicted_p10: twin.rul_hours.p10,
    predicted_p90: twin.rul_hours.p90,
  });
  if (evalSeries.length > 600) evalSeries.shift();
  return twin;
}

let current = stepTwin();
addEvent("info", "Mock twin started (normal_operation)");

const wsClients = new Set();
const wsV2Clients = new Set();

function buildStateV2(s) {
  const t = s.telemetry || {};
  const exp = s.expected || {};
  const q = s.quality || {};
  const oldById = Object.fromEntries((s.components || []).map((c) => [c.id, c]));
  const mapComp = {
    motor: "motor",
    coupling: "motor",
    shaft: "bearings",
    bearing: "bearings",
    impeller: "impeller",
    volute_casing: "casing",
    wear_rings: "casing",
    mechanical_seal: "seal",
    suction_line: "impeller",
  };
  const compOrder = [
    "motor",
    "coupling",
    "shaft",
    "bearing",
    "impeller",
    "volute_casing",
    "wear_rings",
    "mechanical_seal",
    "suction_line",
  ];
  const components = compOrder.map((id) => {
    const src = oldById[mapComp[id]] || { health: 0.96, risk: 0.04, status: "normal" };
    const isFault = s.diagnosis?.component && mapComp[id] === s.diagnosis.component && id === mapComp[id].replace("bearings", "bearing").replace("seal", "mechanical_seal").replace("casing", "volute_casing");
    const hasTrend = src.status !== "normal" && s.rul_hours;
    return {
      id,
      health: +(src.health * 100).toFixed(1),
      index: +(src.risk ?? 1 - src.health).toFixed(4),
      z: +(src.status === "critical" ? 5.2 : src.status === "warning" ? 3.1 : 0.4).toFixed(2),
      alert: Boolean(isFault || src.status !== "normal"),
      data_quality: q.vibration_mm_s === "stuck" && id === "bearing" ? "reduced" : "ok",
      rul: hasTrend
        ? { p10: s.rul_hours.p10, p50: s.rul_hours.p50, p90: s.rul_hours.p90, reason: null }
        : { p10: null, p50: null, p90: null, reason: "healthy" },
    };
  });

  const sigPairs = [
    ["vibration", "vibration_mm_s", 1.8, 0.25],
    ["bearing_temp", "bearing_temp_c", 48.0, 2.0],
    ["motor_temp", "motor_temp_c", 62.0, 2.5],
    ["suction_pressure", "suction_pressure_bar", 1.7, 0.12],
    ["discharge_pressure", "discharge_pressure_bar", 5.2, 0.25],
    ["flow_rate", "flow_m3h", 118.0, 4.0],
    ["rpm", "speed_rpm", 2900.0, 15.0],
    ["motor_current", "motor_current_a", 40.0, 2.2],
    ["seal_leakage", "seal_leakage_ml_min", 0.5, 0.3],
  ];
  const signals = sigPairs.map(([id, k, defVal, sigma]) => {
    const meas = t[k] ?? defVal;
    const ex = exp[k] ?? defVal;
    const res = +(meas - ex).toFixed(3);
    return {
      id,
      measured: +Number(meas).toFixed(3),
      expected: +Number(ex).toFixed(3),
      residual: res,
      z: +(Math.abs(res) / sigma).toFixed(2),
      quality: q[k] || "ok",
    };
  });

  const dComp = s.diagnosis?.component
    ? s.diagnosis.component.replace("bearings", "bearing").replace("seal", "mechanical_seal").replace("casing", "volute_casing")
    : null;
  const diagnosis = s.diagnosis
    ? {
        verdict: s.diagnosis.sensor_fault ? "sensor" : "asset",
        top3: dComp ? [{ mode: s.diagnosis.failure_mode, component: dComp, probability: s.diagnosis.confidence ?? 0.9 }] : [],
        causal_path: dComp ? ["shaft", dComp] : [],
        faulty_sensors: s.diagnosis.sensor_fault ? ["vibration"] : [],
        reasons: s.diagnosis.evidence || [],
      }
    : null;

  return {
    tick: s.tick,
    scenario: s.scenario,
    status: s.status === "normal" ? "normal" : "alert",
    status_reason: s.diagnosis ? (s.diagnosis.sensor_fault ? "sensor fault" : s.diagnosis.failure_mode) : "healthy",
    pump_state: "running",
    trip: null,
    twin_time: { iso: new Date().toISOString(), hours: +((s.tick * 0.5) / 60).toFixed(2) },
    speed: sim.speed,
    playing: sim.playing,
    cycle_ms: 8.4,
    context: { load: +((t.load_pct ?? 60) / 100).toFixed(3), ambient: t.ambient_temp_c ?? 28 },
    components,
    signals,
    diagnosis,
    risk_24h: { p: s.risk, lo: +Math.max(0, s.risk - 0.08).toFixed(3), hi: +Math.min(1, s.risk + 0.08).toFixed(3), calibrated: false },
  };
}

function encodeWsTextFrame(text) {
  const payload = Buffer.from(text, "utf8");
  const len = payload.length;
  if (len < 126) return Buffer.concat([Buffer.from([0x81, len]), payload]);
  if (len < 65536) {
    const header = Buffer.alloc(4);
    header[0] = 0x81;
    header[1] = 126;
    header.writeUInt16BE(len, 2);
    return Buffer.concat([header, payload]);
  }
  const header = Buffer.alloc(10);
  header[0] = 0x81;
  header[1] = 127;
  header.writeBigUInt64BE(BigInt(len), 2);
  return Buffer.concat([header, payload]);
}

function broadcastState() {
  const frame = encodeWsTextFrame(JSON.stringify({ type: "state", data: current }));
  for (const socket of wsClients) {
    if (socket.destroyed || !socket.writable) {
      wsClients.delete(socket);
      continue;
    }
    socket.write(frame);
  }
  if (wsV2Clients.size) {
    const frameV2 = encodeWsTextFrame(JSON.stringify({ type: "state_v2", data: buildStateV2(current) }));
    for (const socket of wsV2Clients) {
      if (socket.destroyed || !socket.writable) {
        wsV2Clients.delete(socket);
        continue;
      }
      socket.write(frameV2);
    }
  }
}

let timer = null;
function schedule() {
  clearInterval(timer);
  timer = setInterval(() => {
    if (!sim.playing) return;
    current = stepTwin();
    broadcastState();
  }, Math.max(80, Math.round(1000 / sim.speed)));
}
schedule();

function sendJson(res, statusCode, payload) {
  res.writeHead(statusCode, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  });
  res.end(JSON.stringify(payload));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const raw = Buffer.concat(chunks).toString("utf8").trim();
      if (!raw) return resolve({});
      try {
        resolve(JSON.parse(raw));
      } catch {
        reject(new Error("Invalid JSON body"));
      }
    });
    req.on("error", reject);
  });
}

function runFrontendWhatIf(b) {
  const base = { rul_hours: 180, risk: 0.32, downtime_hours: 6, cost_usd: 4200 };
  const load = Number(b.load_delta_pct || 0);
  const amb = Number(b.ambient_delta_c || 0);
  const delay = Number(b.delay_maintenance_days || 0);
  const wear = 1 + Math.max(0, load) * 0.012 + Math.max(0, amb) * 0.008;
  const rul = Math.max(1, base.rul_hours / wear - delay * 24 * 0.35);
  const risk = clamp(base.risk * wear + delay * 0.025, 0, 1);
  const downtime = base.downtime_hours * (1 + (risk - base.risk) * 2.5);
  const cost = base.cost_usd * (1 + (risk - base.risk) * 3);
  const rec =
    risk > 0.6
      ? "Schedule bearing replacement immediately"
      : risk > 0.35
      ? "Schedule maintenance within 72 hours"
      : "Continue monitoring";
  return {
    inputs: { load_delta_pct: load, ambient_delta_c: amb, delay_maintenance_days: delay },
    baseline: base,
    result: {
      rul_hours: +rul.toFixed(1),
      risk: +risk.toFixed(3),
      downtime_hours: +downtime.toFixed(1),
      cost_usd: Math.round(cost),
    },
    recommendation: rec,
    factors: [
      { name: "Operating load", weight: +(load * 0.012).toFixed(3) },
      { name: "Ambient temperature", weight: +(amb * 0.008).toFixed(3) },
      { name: "Maintenance delay", weight: +(delay * 0.025).toFixed(3) },
    ],
    trajectory: Array.from({ length: 15 }, (_, i) => ({
      day: i,
      baseline_risk: +clamp(base.risk + i * 0.012, 0, 1).toFixed(3),
      scenario_risk: +clamp(base.risk * wear + i * (0.012 + load * 0.0006), 0, 1).toFixed(3),
    })),
  };
}

function runAiMlWhatIf(component, opts) {
  const loadFactor = opts.load_factor ?? 1.0;
  const ambientDelta = opts.ambient_delta ?? 0.0;
  if (loadFactor < 0.3 || loadFactor > 1.5 || ambientDelta < -15 || ambientDelta > 20) {
    return { error: 422, message: "What-if lever value out of allowed range" };
  }
  const baseIdx = 0.29;
  const rate = 0.022 * (loadFactor ** 3.0) * Math.max(0, 1 + 0.02 * ambientDelta);
  const path = Array.from({ length: 49 }, (_, h) => Math.min(1.5, +(baseIdx + h * rate).toFixed(4)));
  return {
    baseline: { component, hours_to_limit: 33, peak_index: 1.346, expected_healthy_signals: whatifTemplate.baseline?.expected_healthy_signals },
    modified: { component, index_path: path, hours_to_limit: path.findIndex((v) => v >= 1.0), peak_index: Math.max(...path) },
  };
}

function recommendation() {
  const s = current;
  const urgent = s.status === "critical";
  const warn = s.status === "warning";
  const comp = s.diagnosis?.component;
  return {
    action: urgent
      ? `Stop and service ${comp || "pump"} now`
      : warn
      ? `Schedule ${comp || "inspection"} maintenance within 72h`
      : "Continue normal operation",
    urgency: s.status,
    component: comp || null,
    confidence: s.diagnosis?.confidence ?? 0.9,
    approval: sim.approval,
    explanation: s.diagnosis
      ? [
          `Diagnosis: ${s.diagnosis.label}`,
          ...s.diagnosis.evidence,
          `Estimated RUL ${s.rul_hours.p50} h (P10 ${s.rul_hours.p10}, P90 ${s.rul_hours.p90})`,
        ]
      : ["All signals within load-conditioned expectation."],
    cost_if_ignored_usd: urgent ? 18000 : warn ? 9000 : 0,
  };
}

const server = http.createServer(async (req, res) => {
  if (req.method === "OPTIONS") return sendJson(res, 204, {});
  const urlObj = new URL(req.url, `http://${req.headers.host || `${HOST}:${PORT}`}`);
  const p = urlObj.pathname;

  try {
    if (req.method === "GET" && (p === "/health" || p === "/api/health")) {
      return sendJson(res, 200, { status: "ok", mode: "mock", asset_id: "centrifugal_pump_01" });
    }
    if (req.method === "GET" && p === "/api/state") return sendJson(res, 200, current);
    if (req.method === "GET" && p === "/api/v2/state") return sendJson(res, 200, buildStateV2(current));
    if (req.method === "GET" && p === "/api/components") return sendJson(res, 200, current.components);

    if (req.method === "GET" && p === "/api/telemetry") {
      const limit = Number(urlObj.searchParams.get("limit") || 120);
      return sendJson(res, 200, history.slice(-limit));
    }

    if (req.method === "POST" && p === "/api/telemetry") {
      const body = await readBody(req);
      const rows = Array.isArray(body) ? body : [body];
      if (!rows.length) return sendJson(res, 422, { detail: "send at least one sample" });
      const last = rows[rows.length - 1];
      const ts = last.timestamp || last.ts;
      if (!ts) return sendJson(res, 422, { detail: "missing timestamp" });
      if (sim.lastTimestamp && new Date(ts) <= new Date(sim.lastTimestamp)) {
        return sendJson(res, 409, { detail: "timestamps must be newer than data already received" });
      }
      sim.lastTimestamp = String(ts);
      current = stepTwin();
      broadcastState();
      return sendJson(res, 200, current);
    }

    if (req.method === "GET" && p === "/api/forecast") {
      return sendJson(res, 200, {
        rul_hours: current.rul_hours,
        risk: current.risk,
        series: history.slice(-120).map((h) => ({
          tick: h.tick,
          risk: h.risk,
          rul_p50: h.rul_hours.p50,
          rul_p10: h.rul_hours.p10,
          rul_p90: h.rul_hours.p90,
        })),
      });
    }

    if (req.method === "GET" && p === "/api/recommendation") return sendJson(res, 200, recommendation());

    if (req.method === "GET" && p === "/api/evaluation/rul-vs-truth") {
      const rows = evalSeries.slice(-300);
      const err = rows.map((r) => Math.abs(r.predicted_p50 - r.truth_rul));
      const inBand = rows.filter((r) => r.truth_rul >= r.predicted_p10 && r.truth_rul <= r.predicted_p90).length;
      return sendJson(res, 200, {
        series: rows,
        summary: {
          mae_h: rows.length ? +(err.reduce((a, b) => a + b, 0) / rows.length).toFixed(1) : null,
          coverage: rows.length ? +(inBand / rows.length).toFixed(3) : null,
          n: rows.length,
        },
        note: "Ground truth is used for evaluation only, never fed to the predictor.",
      });
    }

    if (req.method === "GET" && p === "/api/graph") {
      return sendJson(res, 200, {
        nodes: [
          { id: "motor", label: "Motor" },
          { id: "bearings", label: "Bearings" },
          { id: "impeller", label: "Impeller" },
          { id: "seal", label: "Mech. seal" },
          { id: "casing", label: "Casing / volute" },
        ],
        edges: [
          { from: "motor", to: "bearings", label: "torque" },
          { from: "bearings", to: "impeller", label: "shaft" },
          { from: "impeller", to: "casing", label: "flow" },
          { from: "seal", to: "casing", label: "sealing" },
          { from: "bearings", to: "seal", label: "alignment" },
        ],
      });
    }

    if (req.method === "GET" && p === "/api/failure-modes") {
      return sendJson(res, 200, FRONTEND_FAILURE_MODES);
    }

    if (req.method === "GET" && p === "/api/events") return sendJson(res, 200, events);
    if (req.method === "GET" && p === "/api/scenarios") return sendJson(res, 200, SCENARIOS);

    if (req.method === "GET" && (p === "/api/metrics" || p === "/api/evaluation")) {
      return sendJson(res, 200, {
        precision: 0.94,
        recall: 0.91,
        f1: 0.925,
        false_alarm_rate: 0.02,
        detection_latency_s: 14,
        rul_mae_h: 38,
        warning_lead_time_h: 96,
        api_p95_ms: 22,
        note: "MOCK values for UI development only",
      });
    }

    if (req.method === "POST" && p === "/api/whatif") {
      const b = await readBody(req);
      if ("load_factor" in b || "component" in b) {
        const comp = b.component || "bearing";
        if (failureModesRaw && !["bearing", "motor", "impeller", "seal", "bearings"].includes(comp)) {
          return sendJson(res, 404, { detail: "unknown component" });
        }
        const out = runAiMlWhatIf(comp, b);
        if (out.error) return sendJson(res, out.error, { detail: out.message });
        return sendJson(res, 200, out);
      }
      return sendJson(res, 200, runFrontendWhatIf(b));
    }

    if (req.method === "POST" && p === "/api/scenarios/inject") {
      const b = await readBody(req);
      const scen = String(b.scenario || b.fault || "normal_operation");
      if (![...SCENARIOS, "sensor_fault"].includes(scen)) {
        return sendJson(res, 400, { error: "unknown scenario" });
      }
      sim.scenario = scen;
      sim.pendingFaultStart = sim.tick;
      sim.approval = null;
      addEvent("info", `Scenario injected: ${scen}`);
      current = stepTwin();
      broadcastState();
      return sendJson(res, 200, { ok: true, scenario: scen });
    }

    if (req.method === "POST" && p === "/api/reset") {
      sim = { scenario: "normal_operation", tick: 0, playing: true, speed: 1, pendingFaultStart: 0, approval: null, lastTimestamp: null };
      history = [];
      evalSeries = [];
      current = stepTwin();
      addEvent("info", "Twin reset");
      broadcastState();
      return sendJson(res, 200, { ok: true });
    }

    if (p.startsWith("/api/replay/") && req.method === "POST") {
      const b = await readBody(req);
      const a = p.split("/").pop();
      if (a === "play" || a === "start") sim.playing = true;
      else if (a === "pause" || a === "stop") sim.playing = false;
      else if (a === "speed") {
        sim.speed = clamp(Number(b.speed) || 1, 0.25, 10);
        schedule();
      } else if (a === "reset") {
        sim.tick = 0;
        sim.scenario = "normal_operation";
        sim.pendingFaultStart = 0;
        sim.approval = null;
        sim.lastTimestamp = null;
        history = [];
        evalSeries = [];
        current = stepTwin();
        broadcastState();
      } else {
        return sendJson(res, 404, { error: "unknown replay action" });
      }
      return sendJson(res, 200, { ok: true, playing: sim.playing, speed: sim.speed });
    }

    if (req.method === "POST" && p === "/api/approval") {
      const b = await readBody(req);
      if (!["approve", "reject", "modify"].includes(b.decision)) {
        return sendJson(res, 400, { error: "invalid decision" });
      }
      sim.approval = { decision: b.decision, ts: Date.now(), note: b.note || "" };
      addEvent("info", `Engineer ${b.decision}d the recommendation`.replace("modifyd", "modified"));
      return sendJson(res, 200, sim.approval);
    }

    return sendJson(res, 404, { error: `Route ${req.method} ${p} not found` });
  } catch (err) {
    return sendJson(res, 400, { error: err.message });
  }
});

server.on("upgrade", (req, socket) => {
  const urlObj = new URL(req.url, `http://${req.headers.host || `${HOST}:${PORT}`}`);
  if (urlObj.pathname !== "/ws/state" && urlObj.pathname !== "/ws/v2/state") {
    socket.destroy();
    return;
  }
  const key = req.headers["sec-websocket-key"];
  if (!key) {
    socket.destroy();
    return;
  }
  const accept = crypto
    .createHash("sha1")
    .update(`${key}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`)
    .digest("base64");

  socket.write(
    [
      "HTTP/1.1 101 Switching Protocols",
      "Upgrade: websocket",
      "Connection: Upgrade",
      `Sec-WebSocket-Accept: ${accept}`,
      "",
      "",
    ].join("\r\n")
  );
  if (urlObj.pathname === "/ws/v2/state") {
    wsV2Clients.add(socket);
    socket.write(encodeWsTextFrame(JSON.stringify({ type: "state_v2", data: buildStateV2(current) })));
    socket.on("close", () => wsV2Clients.delete(socket));
    socket.on("error", () => wsV2Clients.delete(socket));
  } else {
    wsClients.add(socket);
    socket.write(encodeWsTextFrame(JSON.stringify({ type: "state", data: current })));
    socket.on("close", () => wsClients.delete(socket));
    socket.on("error", () => wsClients.delete(socket));
  }
});

if (require.main === module) {
  server.listen(PORT, HOST, () => {
    console.log(`[mock] TwinForgeAI mock server listening at http://${HOST}:${PORT}`);
  });
}

module.exports = { server, stepTwin, runFrontendWhatIf };
