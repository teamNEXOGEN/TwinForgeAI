import { API_URL } from './constants.js';

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function getAuthHeader() {
  const envToken = typeof import.meta !== 'undefined' ? import.meta.env?.VITE_API_TOKEN : null;
  let storedToken = null;
  try {
    storedToken = typeof localStorage !== 'undefined' ? localStorage.getItem('twinforge_token') : null;
  } catch {
    storedToken = null;
  }
  const token = envToken || storedToken;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request(path, options = {}) {
  const { headers: extraHeaders, ...rest } = options;
  const res = await fetch(`${API_URL}${path}`, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...getAuthHeader(), ...extraHeaders },
    ...rest,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).error || detail;
    } catch {
      /* ignore */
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
  getRulVsTruth: () => request('/api/evaluation/rul-vs-truth'),
  getGraph: () => request('/api/graph'),
  getScenarios: (includeExtended = false) => request(`/api/scenarios${includeExtended ? '?include_extended=true' : ''}`),
  getAgents: () => request('/api/agents'),
  getMaintenance: () => request('/api/maintenance'),
  getMaintenanceHistory: () => request('/api/maintenance/history'),
  updateWorkOrder: (id, body) => request(`/api/maintenance/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  createWorkOrderFromRecommendation: () => post('/api/maintenance/from-recommendation', {}),
  runWhatIf: (params, options) => post('/api/whatif', params, options),
  injectScenario: (scenario) => post('/api/scenarios/inject', { scenario }),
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
};
