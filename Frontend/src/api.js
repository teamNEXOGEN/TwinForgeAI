import { API_URL } from './constants.js';

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

let memoryAuthToken = null;
let fallbackSessionId = null;

export function getClientSessionId() {
  try {
    if (typeof sessionStorage !== 'undefined') {
      let sid = sessionStorage.getItem('twinforge_session_id');
      if (!sid) {
        sid =
          typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
            ? crypto.randomUUID().replace(/-/g, '').slice(0, 16)
            : `sess_${Math.random().toString(36).slice(2, 12)}`;
        sessionStorage.setItem('twinforge_session_id', sid);
      }
      return sid;
    }
  } catch {
    /* ignore storage limits */
  }
  if (!fallbackSessionId) {
    fallbackSessionId = `sess_${Math.random().toString(36).slice(2, 12)}`;
  }
  return fallbackSessionId;
}

export function getAuthToken() {
  const envToken = typeof import.meta !== 'undefined' ? import.meta.env?.VITE_API_TOKEN : null;
  let storedToken = null;
  try {
    storedToken = typeof localStorage !== 'undefined' ? localStorage.getItem('twinforge_token') : null;
  } catch {
    storedToken = null;
  }
  return memoryAuthToken || envToken || storedToken || '';
}

export function setAuthToken(token) {
  const clean = typeof token === 'string' ? token.trim() : '';
  memoryAuthToken = clean || null;
  try {
    if (typeof localStorage !== 'undefined') {
      if (clean) localStorage.setItem('twinforge_token', clean);
      else localStorage.removeItem('twinforge_token');
    }
  } catch {
    /* ignore storage limits */
  }
}

function getAuthHeader() {
  const token = getAuthToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request(path, options = {}) {
  const { headers: extraHeaders, ...rest } = options;
  const res = await fetch(`${API_URL}${path}`, {
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-Session-Id': getClientSessionId(),
      ...getAuthHeader(),
      ...extraHeaders,
    },
    ...rest,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).error || detail;
    } catch {
      /* ignore */
    }
    if (res.status === 401 && !getAuthToken()) {
      detail = 'Operator token needed. Add VITE_API_TOKEN=<operator token> to Frontend/.env.local and restart the frontend, or unlock with the token in the Judge Console.';
    }
    throw new ApiError(detail, res.status);
  }
  return res.json();
}

const post = (path, body, options = {}) =>
  request(path, { method: 'POST', body: JSON.stringify(body ?? {}), ...options });

export const api = {
  health: () => request('/api/health'),
  getState: () => request('/api/state'),
  getStateV2: () => request('/api/v2/state'),
  getComponents: () => request('/api/components'),
  getTelemetry: (limit = 120) => request(`/api/telemetry?limit=${limit}`),
  getForecast: () => request('/api/forecast'),
  getRecommendation: () => request('/api/recommendation'),
  getFailureModes: (includeExtended = false) => request(`/api/failure-modes${includeExtended ? '?include_extended=true' : ''}`),
  getEvents: () => request('/api/events'),
  getMetrics: () => request('/api/metrics'),
  getBenchmark: () => request('/api/evaluation/benchmark'),
  getBenchmarks: () => request('/api/evaluation/benchmark'),
  getLiveEvaluation: () => request('/api/evaluation/live'),
  getTrainingReport: () => request('/api/evaluation/training-report'),
  runStressTests: () => post('/api/evaluation/stress-tests', {}),
  getHistoricalReplay: () => request('/api/evaluation/historical-replay'),
  getHistoricalFailures: () => request('/api/replay/historical'),
  getHistoricalFailureReplay: (id) => request(`/api/replay/historical/${encodeURIComponent(id)}`),
  getRulVsTruth: () => request('/api/evaluation/rul-vs-truth'),
  getGraph: () => request('/api/graph'),
  getScenarios: (includeExtended = true) => request(`/api/scenarios${includeExtended ? '?include_extended=true' : ''}`),
  getScenarioMetadata: (includeExtended = true) => request(`/api/scenarios/metadata${includeExtended ? '?include_extended=true' : ''}`),
  getAgents: () => request('/api/agents'),
  getAdminStats: () => request('/api/admin/stats'),
  getMaintenance: () => request('/api/maintenance'),
  getMaintenanceHistory: () => request('/api/maintenance/history'),
  updateWorkOrder: (id, body) => request(`/api/maintenance/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  createWorkOrderFromRecommendation: () => post('/api/maintenance/from-recommendation', {}),
  runWhatIf: (params, options) => post('/api/whatif', params, options),
  injectScenario: (scenario, params = {}) => {
    const body = { scenario };
    if (params.severity !== undefined && params.severity !== null) body.severity = Number(params.severity);
    if (params.onset_offset_h !== undefined && params.onset_offset_h !== null) body.onset_offset_h = Number(params.onset_offset_h);
    if (params.seed !== undefined && params.seed !== null && params.seed !== '') body.seed = Number(params.seed);
    return post('/api/scenarios/inject', body);
  },
  replay: (action, body) => post(`/api/replay/${action}`, body),
  submitApproval: (decision, note = '', extra = {}) =>
    post('/api/approval', {
      decision,
      note,
      reason: extra.reason ?? note,
      ...(extra.user ? { user: extra.user } : {}),
      ...(extra.new_action ? { new_action: extra.new_action } : {}),
      ...(extra.repair_in_hours !== undefined && extra.repair_in_hours !== null
        ? { repair_in_hours: extra.repair_in_hours }
        : {}),
    }),
  getApprovalAudit: () => request('/api/approval/audit'),
  switchEngine: (mode) => post('/api/admin/engine', { mode }),
  getCalibration: () => request('/api/calibration'),
  calibrate: (body = {}) => post('/api/calibrate', body),
};
