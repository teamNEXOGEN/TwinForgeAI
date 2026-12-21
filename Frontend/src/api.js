import { API_URL } from './constants.js';

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, options = {}) {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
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

const post = (path, body) => request(path, { method: 'POST', body: JSON.stringify(body ?? {}) });

export const api = {
  health: () => request('/api/health'),
  getState: () => request('/api/state'),
  getComponents: () => request('/api/components'),
  getTelemetry: (limit = 120) => request(`/api/telemetry?limit=${limit}`),
  getForecast: () => request('/api/forecast'),
  getRecommendation: () => request('/api/recommendation'),
  getFailureModes: () => request('/api/failure-modes'),
  getEvents: () => request('/api/events'),
  getMetrics: () => request('/api/metrics'),
  getBenchmarks: () => request('/api/evaluation/benchmarks'),
  getHistoricalReplay: () => request('/api/evaluation/historical-replay'),
  getRulVsTruth: () => request('/api/evaluation/rul-vs-truth'),
  getGraph: () => request('/api/graph'),
  getScenarios: () => request('/api/scenarios'),
  getAgents: () => request('/api/agents'),
  getMaintenance: () => request('/api/maintenance'),
  getMaintenanceHistory: () => request('/api/maintenance/history'),
  createWorkOrderFromRecommendation: () => post('/api/maintenance/from-recommendation', {}),
  runWhatIf: (params) => post('/api/whatif', params),
  injectScenario: (scenario) => post('/api/scenarios/inject', { scenario }),
  replay: (action, body) => post(`/api/replay/${action}`, body),
  submitApproval: (decision, note = '') => post('/api/approval', { decision, note }),
};
