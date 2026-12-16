/**
 * Standalone zero-dependency mock API + WebSocket server for TwinForgeAI.
 * Lets the frontend dashboard run without the Python backend.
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
const failureModesData = readJson("mock_failure_modes.json");

const COMPONENT_LINKS = {
  motor: ["coupling"],
  coupling: ["shaft"],
  shaft: ["bearing", "impeller", "mechanical_seal"],
  bearing: [],
  impeller: ["volute_casing", "wear_rings"],
  volute_casing: [],
  wear_rings: [],
  mechanical_seal: [],
  suction_line: ["impeller"],
};

function makeHealthyState(load = 0.78, ambient = 28.0, ts = new Date().toISOString().slice(0, 19)) {
  const s = JSON.parse(JSON.stringify(initialStateTemplate));
  s.timestamp = ts;
  s.load = load;
  s.ambient = ambient;
  s.overall_health = 98.5;
  s.diagnosis = {
    status: "normal",
    likely_source: null,
    likely_failure_mode: null,
    faulty_sensors: [],
    upstream_roots: [],
    propagation_chains: [],
    top_signals: [],
    reasons: [],
  };

  for (const sig of Object.keys(s.signals)) {
    const entry = s.signals[sig];
    if (sig === "load") {
      entry.value = load;
    } else if (sig === "ambient_temp") {
      entry.value = ambient;
    } else if (entry.expected !== null) {
      entry.value = entry.expected;
    }
    entry.quality = "ok";
  }

  for (const comp of Object.keys(s.components)) {
    s.components[comp] = {
      health: 98.5,
      index: 0.015,
      anomaly_score: 0.35,
      alert: false,
      data_quality: "ok",
    };
  }
  return s;
}

let state = JSON.parse(JSON.stringify(initialStateTemplate));
let events = [
  {
    ts: state.timestamp,
    kind: "alert",
    component: "bearing",
    likely_source: "bearing",
    likely_failure_mode: "bearing_wear",
  },
];
let maintenanceHistory = [
  { ts: "2026-12-20T09:00:00", component: "bearing", work: "lubrication" },
];
let reviewOverrides = {};
let replayTimer = null;
let replaySpeedMs = 1000;
let replayStep = 0;

const wsClients = new Set();

function encodeWsTextFrame(text) {
  const payload = Buffer.from(text, "utf8");
  const len = payload.length;
  if (len < 126) {
    return Buffer.concat([Buffer.from([0x81, len]), payload]);
  }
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
  const frame = encodeWsTextFrame(JSON.stringify(state));
  for (const socket of wsClients) {
    if (socket.destroyed || !socket.writable) {
      wsClients.delete(socket);
      continue;
    }
    socket.write(frame);
  }
}

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  });
  res.end(body);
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

function recomputeOverallHealth() {
  const healths = Object.values(state.components).map((c) => c.health);
  state.overall_health = Math.round(Math.min(...healths) * 10) / 10;
}

function getForecast(component) {
  const c = state.components[component];
  const mode = state.diagnosis?.likely_failure_mode;
  const fm = mode ? failureModesData.failure_modes[mode] : null;
  if (fm && fm.component === component && c.index >= 0.15) {
    return fm.forecast;
  }
  if (c.index >= 0.15) {
    const rate = 0.02;
    const left = Math.max(0, 1 - c.index);
    const rul = left / rate;
    return {
      status: "degrading",
      rul_h: Math.round(rul * 10) / 10,
      rul_low_h: Math.round(rul * 0.75 * 10) / 10,
      rul_high_h: Math.round(rul * 1.4 * 10) / 10,
      risk_in_horizon: Math.min(1, Math.round((24 * rate / Math.max(left, 0.05)) * 100) / 100),
      rate_per_h: rate,
    };
  }
  return {
    status: "no_trend",
    rul_h: null,
    rul_low_h: null,
    rul_high_h: null,
    risk_in_horizon: null,
    rate_per_h: 0.0,
  };
}

function getRecommendation(component) {
  if (reviewOverrides[component]) {
    return reviewOverrides[component];
  }
  const c = state.components[component];
  const fc = getForecast(component);
  const mode = state.diagnosis?.likely_failure_mode;
  const fm = mode ? failureModesData.failure_modes[mode] : null;
  if (fm && (fm.component === component || mode === "sensor_fault" && component === "bearing")) {
    return JSON.parse(JSON.stringify(fm.recommendation));
  }

  let action = "CONTINUE_OPERATION";
  if (c.data_quality === "unknown") action = "CHECK_SENSORS";
  else if (c.index >= 1.0 || (fc.status === "degrading" && fc.rul_low_h <= 12)) action = "REDUCE_LOAD_AND_REPAIR_NOW";
  else if (fc.status === "degrading" && fc.risk_in_horizon * 50 > 5) action = "SCHEDULE_REPAIR";
  else if (c.alert || fc.status === "degrading") action = "INSPECT";

  const past = maintenanceHistory
    .filter((h) => h.component === component && h.ts <= state.timestamp)
    .sort((a, b) => (a.ts < b.ts ? 1 : -1));
  const reasons = [
    `health ${c.health}/100`,
    `anomaly score ${c.anomaly_score}`,
    `data quality ${c.data_quality}`,
    past.length
      ? `last maintenance: ${past[0].work} on ${past[0].ts.slice(0, 10)}`
      : "no maintenance record for this component",
  ];
  return { component, action, reasons, status: "pending_engineer_review" };
}

function runWhatIf(component, opts) {
  const loadFactor = opts.load_factor ?? 1.0;
  const ambientDelta = opts.ambient_delta ?? 0.0;
  const extraDamage = opts.extra_damage ?? 0.0;
  const repairAtH = opts.repair_at_h ?? null;
  const hours = opts.hours ?? 48;

  if (loadFactor < 0.3 || loadFactor > 1.5 || ambientDelta < -15 || ambientDelta > 20 || extraDamage < 0 || extraDamage > 0.8) {
    return { error: 422, message: "What-if lever value out of allowed range" };
  }
  if (repairAtH !== null && (repairAtH < 0 || repairAtH > 48)) {
    return { error: 422, message: "repair_at_h must be between 0 and 48" };
  }

  const fc = getForecast(component);
  const baseRate = Math.max(fc.rate_per_h || 0, 0);
  const baseIdx = state.components[component].index;

  function project(lf, ad, ed, repH) {
    const load = Math.round((state.load || 0.7) * lf * 1000) / 1000;
    const ambient = Math.round(((state.ambient || 28.0) + ad) * 100) / 100;
    const accel = (lf ** 3.0) * Math.max(0.0, 1.0 + 0.02 * ad);
    let rate = baseRate * accel;
    let idx = Math.min(1.0, baseIdx + ed);
    const path = [];
    for (let h = 0; h <= hours; h += 1) {
      if (repH !== null && h >= repH) {
        idx = Math.min(idx, 0.05);
        rate = 0.0;
      }
      path.push(Math.round(Math.min(idx, 1.5) * 10000) / 10000);
      idx += rate;
    }
    const crossing = path.findIndex((v) => v >= 1.0);
    return {
      component,
      load,
      ambient,
      index_path: path,
      hours_to_limit: crossing === -1 ? null : crossing,
      peak_index: Math.max(...path),
      hours_above_limit: path.filter((v) => v >= 1.0).length,
      expected_healthy_signals: whatifTemplate.baseline.expected_healthy_signals,
      extrapolating: load < 0.35 || load > 1.25,
      assumptions: [
        "degradation rate scales with load^3.0",
        "+2% rate per +1 degC",
        "no new fault mode appears",
      ],
    };
  }

  return {
    baseline: project(1.0, 0.0, 0.0, null),
    modified: project(loadFactor, ambientDelta, extraDamage, repairAtH),
  };
}

function injectScenario(scenarioName) {
  reviewOverrides = {};
  const ts = new Date().toISOString().slice(0, 19);

  if (scenarioName === "normal" || scenarioName === "normal_operation") {
    state = makeHealthyState(0.75, 28.0, ts);
    events.unshift({ ts, kind: "scenario", scenario: scenarioName });
    broadcastState();
    return state;
  }

  if (scenarioName === "high_load_normal") {
    state = makeHealthyState(1.25, 30.0, ts);
    events.unshift({ ts, kind: "scenario", scenario: scenarioName });
    broadcastState();
    return state;
  }

  const fm = failureModesData.failure_modes[scenarioName];
  if (!fm) {
    return null;
  }

  state = makeHealthyState(0.85, 29.4, ts);
  for (const [sig, delta] of Object.entries(fm.signal_deltas || {})) {
    if (state.signals[sig] && state.signals[sig].expected !== null) {
      state.signals[sig].value = Math.round((state.signals[sig].expected + delta) * 100) / 100;
    }
  }
  state.components[fm.component] = { ...fm.component_state };

  if (scenarioName === "sensor_fault") {
    state.signals.bearing_temp.value = null;
    state.signals.bearing_temp.quality = "missing";
    state.signals.vibration.value = null;
    state.signals.vibration.quality = "stuck";
    state.diagnosis = {
      status: "sensor_fault",
      likely_source: null,
      likely_failure_mode: "sensor_fault",
      faulty_sensors: ["bearing_temp", "vibration"],
      upstream_roots: [],
      propagation_chains: [],
      top_signals: [],
      reasons: ["quality check flagged sensors: bearing_temp, vibration"],
    };
  } else {
    state.diagnosis = {
      status: "alert",
      likely_source: fm.component,
      likely_failure_mode: fm.name,
      faulty_sensors: [],
      upstream_roots: [fm.component],
      propagation_chains: [[fm.component]],
      top_signals: Object.entries(fm.signal_deltas || {}).map(([sig, d]) => ({
        signal: sig,
        z_score: d >= 0 ? 5.2 : -5.2,
        abs_z: 5.2,
        direction: d >= 0 ? "high" : "low",
      })),
      reasons: [
        `likely affected component is '${fm.component}'`,
        `likely failure mode '${fm.name}': ${fm.expected_signal_pattern}`,
      ],
    };
  }

  recomputeOverallHealth();
  events.unshift({
    ts,
    kind: scenarioName === "sensor_fault" ? "sensor_fault" : "alert",
    component: fm.component,
    likely_source: scenarioName === "sensor_fault" ? null : fm.component,
    likely_failure_mode: fm.name,
  });
  events = events.slice(0, 50);
  broadcastState();
  return state;
}

const server = http.createServer(async (req, res) => {
  const urlObj = new URL(req.url, `http://${req.headers.host || `${HOST}:${PORT}`}`);
  const pathname = urlObj.pathname;

  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    });
    return res.end();
  }

  try {
    if (req.method === "GET" && pathname === "/health") {
      return sendJson(res, 200, { status: "ok", mode: "mock", asset_id: state.asset_id });
    }

    if (req.method === "GET" && pathname === "/api/state") {
      return sendJson(res, 200, state);
    }

    if (req.method === "GET" && pathname === "/api/components") {
      const items = Object.entries(state.components).map(([name, c]) => ({
        name,
        feeds: COMPONENT_LINKS[name] || [],
        ...c,
      }));
      return sendJson(res, 200, { asset_id: state.asset_id, components: items, graph: COMPONENT_LINKS });
    }

    if (req.method === "POST" && pathname === "/api/telemetry") {
      const body = await readBody(req);
      if (!Array.isArray(body) || body.length === 0) {
        return sendJson(res, 422, { detail: "send at least one sample" });
      }
      const last = body[body.length - 1];
      if (!last.timestamp) {
        return sendJson(res, 422, { detail: "missing timestamp" });
      }
      if (state.timestamp && new Date(last.timestamp) <= new Date(state.timestamp)) {
        return sendJson(res, 409, { detail: "timestamps must be newer than data already received" });
      }
      state.timestamp = String(last.timestamp);
      if (typeof last.load === "number") state.load = last.load;
      if (typeof last.ambient_temp === "number") state.ambient = last.ambient_temp;
      for (const sig of Object.keys(state.signals)) {
        if (sig in last) {
          state.signals[sig].value = last[sig];
          state.signals[sig].quality = last[sig] === null ? "missing" : "ok";
        }
      }
      broadcastState();
      return sendJson(res, 200, state);
    }

    const fcMatch = pathname.match(/^\/api\/components\/([^/]+)\/forecast$/);
    if (req.method === "GET" && fcMatch) {
      const comp = decodeURIComponent(fcMatch[1]);
      if (!state.components[comp]) {
        return sendJson(res, 404, { detail: "unknown component" });
      }
      return sendJson(res, 200, getForecast(comp));
    }

    const recMatch = pathname.match(/^\/api\/components\/([^/]+)\/recommendation$/);
    if (req.method === "GET" && recMatch) {
      const comp = decodeURIComponent(recMatch[1]);
      if (!state.components[comp]) {
        return sendJson(res, 404, { detail: "unknown component" });
      }
      return sendJson(res, 200, getRecommendation(comp));
    }

    const appMatch = pathname.match(/^\/api\/components\/([^/]+)\/approval$/);
    if (req.method === "POST" && (pathname === "/api/approval" || appMatch)) {
      const body = await readBody(req);
      const comp = appMatch ? decodeURIComponent(appMatch[1]) : body.component;
      if (!comp || !state.components[comp]) {
        return sendJson(res, 404, { detail: "unknown component" });
      }
      const decision = String(body.decision || "approve").toLowerCase();
      const base = getRecommendation(comp);
      const updated = {
        ...base,
        ai_action: base.ai_action || base.action,
        status: decision === "reject" ? "rejected" : decision === "modify" ? "modified" : "approved",
        action: decision === "modify" && body.new_action ? body.new_action : base.action,
        reviewed_by: body.reviewer || "demo_engineer",
        reviewed_at: new Date().toISOString(),
        review_notes: body.notes || "",
      };
      reviewOverrides[comp] = updated;
      events.unshift({ ts: state.timestamp, kind: "approval", component: comp, status: updated.status });
      events = events.slice(0, 50);
      return sendJson(res, 200, updated);
    }

    if (req.method === "POST" && pathname === "/api/whatif") {
      const body = await readBody(req);
      const comp = body.component;
      if (!comp || !state.components[comp]) {
        return sendJson(res, 404, { detail: "unknown component" });
      }
      const out = runWhatIf(comp, body);
      if (out.error) {
        return sendJson(res, out.error, { detail: out.message });
      }
      events.unshift({
        ts: state.timestamp,
        kind: "scenario",
        component: comp,
        hours_to_limit: out.modified.hours_to_limit,
      });
      events = events.slice(0, 50);
      return sendJson(res, 200, out);
    }

    if (req.method === "POST" && pathname === "/api/maintenance") {
      const body = await readBody(req);
      if (!body.ts || !body.component || typeof body.work !== "string" || body.work.length < 3) {
        return sendJson(res, 422, { detail: "invalid maintenance record" });
      }
      const record = { ts: body.ts, component: body.component, work: body.work };
      maintenanceHistory.push(record);
      events.unshift({ ts: record.ts, kind: "maintenance", ...record });
      events = events.slice(0, 50);
      return sendJson(res, 200, record);
    }

    if (req.method === "GET" && pathname === "/api/events") {
      return sendJson(res, 200, events.slice(0, 50));
    }

    if (req.method === "POST" && pathname === "/api/scenarios/inject") {
      const body = await readBody(req);
      const scen = String(body.scenario || body.fault || "bearing_wear");
      const updated = injectScenario(scen);
      if (!updated) {
        return sendJson(res, 404, { detail: `unknown scenario '${scen}'` });
      }
      return sendJson(res, 200, updated);
    }

    if (req.method === "POST" && pathname === "/api/reset") {
      if (replayTimer) {
        clearInterval(replayTimer);
        replayTimer = null;
      }
      reviewOverrides = {};
      state = makeHealthyState(0.75, 28.0);
      events = [{ ts: state.timestamp, kind: "reset", component: "system" }];
      broadcastState();
      return sendJson(res, 200, { ok: true });
    }

    if (req.method === "POST" && pathname === "/api/replay/start") {
      if (replayTimer) clearInterval(replayTimer);
      replayTimer = setInterval(() => {
        replayStep += 1;
        const nextTs = new Date(Date.now() + replayStep * 60000).toISOString().slice(0, 19);
        state.timestamp = nextTs;
        state.load = Math.round((0.75 + 0.15 * Math.sin(replayStep / 4)) * 1000) / 1000;
        broadcastState();
      }, replaySpeedMs);
      return sendJson(res, 200, { running: true, speed_ms: replaySpeedMs });
    }

    if (req.method === "POST" && pathname === "/api/replay/stop") {
      if (replayTimer) {
        clearInterval(replayTimer);
        replayTimer = null;
      }
      return sendJson(res, 200, { running: false });
    }

    if (req.method === "POST" && pathname === "/api/replay/speed") {
      const body = await readBody(req);
      replaySpeedMs = Math.max(100, Math.min(5000, Number(body.speed_ms || 1000)));
      return sendJson(res, 200, { speed_ms: replaySpeedMs });
    }

    if (req.method === "GET" && (pathname === "/api/metrics" || pathname === "/api/evaluation")) {
      return sendJson(res, 200, {
        note: "Mock illustrative metrics; ground truth is display-only and never fed into pipeline.",
        a1_monitoring: {
          precision: 0.94,
          recall: 0.91,
          f1: 0.92,
          false_alarms_per_day: 0.0,
          delay_min: 18.0,
          fault_localization_accuracy: 0.95,
        },
        a2_prediction: {
          lead_time_h: 22.5,
          rul_mae_h: 4.8,
          brier_score: 0.09,
          coverage: 0.85,
          missed_failure_rate: 0.0,
        },
        latency: {
          sync_median_ms: 14.2,
          sync_p95_ms: 28.6,
          whatif_median_ms: 6.5,
        },
        truth_comparison: [
          { hour: 12, predicted_rul_h: 58, true_rul_h: 54 },
          { hour: 24, predicted_rul_h: 44, true_rul_h: 42 },
          { hour: 36, predicted_rul_h: 31, true_rul_h: 30 },
          { hour: 48, predicted_rul_h: 19, true_rul_h: 18 },
        ],
      });
    }

    return sendJson(res, 404, { detail: `Route ${req.method} ${pathname} not found` });
  } catch (err) {
    return sendJson(res, 400, { detail: err.message });
  }
});

server.on("upgrade", (req, socket) => {
  const urlObj = new URL(req.url, `http://${req.headers.host || `${HOST}:${PORT}`}`);
  if (urlObj.pathname !== "/ws/state") {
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
  wsClients.add(socket);
  socket.write(encodeWsTextFrame(JSON.stringify(state)));
  socket.on("close", () => wsClients.delete(socket));
  socket.on("error", () => wsClients.delete(socket));
});

if (require.main === module) {
  server.listen(PORT, HOST, () => {
    console.log(`TwinForgeAI mock server listening at http://${HOST}:${PORT}`);
  });
}

module.exports = { server, injectScenario, runWhatIf };
