import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import App from '../../src/App.jsx';
import ScenarioInjector from '../../src/components/ScenarioInjector.jsx';
import { TOUR_STEPS } from '../../src/components/GuidedTour.jsx';
import { api, ApiError, setAuthToken } from '../../src/api.js';
import { ALL_SCENARIOS, SCENARIO_LABELS } from '../../src/constants.js';

vi.mock('../../src/ws.js', () => ({
  createStateSocket: ({ onStatus }) => {
    onStatus('open');
    return { close() {} };
  },
}));

const sampleStateV2 = {
  tick: 15,
  status: 'normal',
  scenario: 'normal_operation',
  pump_state: 'running',
  speed: 1,
  playing: true,
  twin_clock: '2027-01-01T00:15:00+00:00',
  engine_mode: 'twinforge',
  is_fallback: false,
  forecaster_loaded: true,
  health_index: 0.96,
  risk_24h: { p: 0.04, lo: 0.01, hi: 0.09, calibrated: true },
  telemetry: { load_pct: 75, ambient_temp_c: 28, speed_rpm: 2900, flow_m3h: 138, suction_pressure_bar: 2.0, discharge_pressure_bar: 6.2 },
  expected: { flow_m3h: 140, discharge_pressure_bar: 6.2 },
  components: [
    { id: 'bearing', health: 0.96, index: 0.04, z: 0.3, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'impeller', health: 0.97, index: 0.03, z: 0.2, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'shaft', health: 0.98, index: 0.02, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'motor', health: 0.97, index: 0.03, z: 0.2, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'mechanical_seal', health: 0.98, index: 0.02, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'coupling', health: 0.98, index: 0.02, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'volute_casing', health: 0.99, index: 0.01, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'wear_rings', health: 0.98, index: 0.02, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
    { id: 'suction_line', health: 0.99, index: 0.01, z: 0.1, alert: false, data_quality: 'ok', rul: { p10: null, p50: null, p90: null, reason: 'healthy' } },
  ],
  signals: [
    { id: 'vibration_mm_s', measured: 2.1, expected: 2.0, residual: 0.1, z: 0.2, quality: 'ok' },
    { id: 'bearing_temp_c', measured: 52, expected: 51, residual: 1.0, z: 0.3, quality: 'ok' },
  ],
  diagnosis: { top3: [], verdict: 'asset', causal_path: [] },
  alerts: [],
};

const whatIfMockResponse = {
  inputs: { load_delta_pct: 30, ambient_delta_c: 0, delay_maintenance_days: 0 },
  baseline: { rul_hours: 120, risk: 0.18, downtime_hours: 4.0, cost_usd: 4200 },
  result: { rul_hours: 82, risk: 0.31, downtime_hours: 6.5, cost_usd: 5400 },
  trajectory: [{ step: 1, index: 0.25, health: 0.75, low: 0.71, high: 0.79 }],
  sensitivity_band: { risk: { min: 0.2, max: 0.4 }, rul_hours: { min: 68, max: 96 }, cost_usd: { min: 4800, max: 6200 } },
  factors: [{ name: 'load_delta', weight: 0.3 }],
  recommendation: 'Schedule bearing service at 24h',
  assumptions: ['Acceleration law n=3, dT=0.02'],
  compute_ms: 9.2,
  extrapolating: false,
};

function stubAppApis() {
  vi.spyOn(api, 'health').mockResolvedValue({
    status: 'ok',
    engine: 'twinforge',
    engine_mode: 'twinforge',
    is_fallback: false,
    forecaster_loaded: true,
    models: [{ name: 'forecaster', loaded: true, version: 'CQR@1', sha256: 'abc123' }],
  });
  vi.spyOn(api, 'getStateV2').mockResolvedValue(sampleStateV2);
  vi.spyOn(api, 'getState').mockResolvedValue(null);
  vi.spyOn(api, 'getTelemetry').mockResolvedValue([]);
  vi.spyOn(api, 'getRecommendation').mockResolvedValue({
    action: 'Continue normal operation',
    urgency: 'normal',
    confidence: 0.94,
    explanation: ['All signals align with baseline'],
  });
  vi.spyOn(api, 'getFailureModes').mockResolvedValue({});
  vi.spyOn(api, 'getEvents').mockResolvedValue([]);
  vi.spyOn(api, 'getGraph').mockResolvedValue({ nodes: [], edges: [] });
  vi.spyOn(api, 'getAgents').mockResolvedValue({ available: true, agents: [] });
  vi.spyOn(api, 'getMaintenance').mockResolvedValue([]);
  vi.spyOn(api, 'getApprovalAudit').mockResolvedValue([]);
  vi.spyOn(api, 'getMetrics').mockResolvedValue({ false_alarms: 0, detection_rate: 1 });
  vi.spyOn(api, 'getBenchmark').mockResolvedValue({});
  vi.spyOn(api, 'getLiveEvaluation').mockResolvedValue({ per_episode: [], confusion_matrix: {}, latency: {} });
  vi.spyOn(api, 'getTrainingReport').mockResolvedValue({});
  vi.spyOn(api, 'getRulVsTruth').mockResolvedValue({ series: [], summary: {} });
}

beforeEach(() => {
  setAuthToken('');
  document.documentElement.classList.remove('presentation-mode');
});

afterEach(() => {
  vi.restoreAllMocks();
  setAuthToken('');
  document.documentElement.classList.remove('presentation-mode');
});

describe('ScenarioInjector expanded faults & parameter controls', () => {
  it('exposes all 18 fault/weather/sensor scenarios and passes severity/onset/seed when tuned', async () => {
    const spy = vi.spyOn(api, 'injectScenario').mockResolvedValue({ ok: true });
    render(<ScenarioInjector current="normal_operation" showParams />);

    for (const key of ['multi_fault', 'extreme_weather', 'sensor_stuck', 'sensor_dropout', 'sensor_drift', 'cavitation']) {
      expect(screen.getByRole('button', { name: SCENARIO_LABELS[key] })).toBeInTheDocument();
    }
    expect(ALL_SCENARIOS).toHaveLength(18);

    await userEvent.type(screen.getByLabelText('Scenario seed'), '77');
    await userEvent.click(screen.getByRole('button', { name: /Multi-fault/i }));
    expect(spy).toHaveBeenCalledWith('multi_fault', { severity: 1, onset_offset_h: 0, seed: 77 });
  });
});

describe('Judge Console Drawer (J), Prompt 17 token gate, Guided 3-Min Tour & Presentation Mode', () => {
  it('stays hidden by default, opens on J locked by Prompt 17, rejects bad tokens, and unlocks all faults & sliders on judge token', async () => {
    stubAppApis();
    vi.spyOn(api, 'getAdminStats').mockImplementation(async () => {
      throw new ApiError('Invalid token', 403);
    });
    const injectSpy = vi.spyOn(api, 'injectScenario').mockResolvedValue({ ok: true, severity: 0.65, onset_offset_h: 4 });
    const replaySpy = vi.spyOn(api, 'replay').mockResolvedValue({ ok: true, playing: true, speed: 1 });

    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    await screen.findByTestId('kpi-health');

    // Hidden by default
    expect(screen.queryByTestId('judge-console-drawer')).not.toBeInTheDocument();

    // Key J opens locked Judge Console requiring judge token
    await userEvent.keyboard('j');
    expect(screen.getByTestId('judge-auth-gate')).toBeInTheDocument();
    expect(screen.queryByTestId('judge-console-unlocked')).not.toBeInTheDocument();

    // Bad token returns 403 & stays locked
    await userEvent.type(screen.getByTestId('judge-token-input'), 'wrong-token');
    await userEvent.click(screen.getByTestId('judge-unlock-btn'));
    expect(await screen.findByTestId('judge-auth-error')).toHaveTextContent('403');
    expect(screen.queryByTestId('judge-console-unlocked')).not.toBeInTheDocument();

    // Valid judge token unlocks full fault matrix, sliders, seed, and reset
    api.getAdminStats.mockResolvedValueOnce({ active_sessions: [] });
    await userEvent.clear(screen.getByTestId('judge-token-input'));
    await userEvent.type(screen.getByTestId('judge-token-input'), 'valid-judge-token');
    await userEvent.click(screen.getByTestId('judge-unlock-btn'));

    expect(await screen.findByTestId('judge-console-unlocked')).toBeInTheDocument();
    for (const s of ALL_SCENARIOS) {
      expect(screen.getByTestId(`judge-inject-${s}`)).toBeInTheDocument();
    }

    await userEvent.clear(screen.getByTestId('judge-seed-input'));
    await userEvent.type(screen.getByTestId('judge-seed-input'), '42');
    await userEvent.click(screen.getByTestId('judge-inject-sensor_drift'));
    expect(injectSpy).toHaveBeenCalledWith('sensor_drift', { severity: 1, onset_offset_h: 0, seed: 42 });

    await userEvent.click(screen.getByTestId('judge-reset-btn'));
    expect(replaySpy).toHaveBeenCalledWith('reset', undefined);
  });

  it('runs the full 8-step Guided Tour with PS 4.5 items without reloading pages, including Three What-Ifs and Presentation mode', async () => {
    stubAppApis();
    const runWhatIfSpy = vi.spyOn(api, 'runWhatIf').mockResolvedValue(whatIfMockResponse);
    const injectSpy = vi.spyOn(api, 'injectScenario').mockResolvedValue({ ok: true });
    const approveSpy = vi.spyOn(api, 'submitApproval').mockResolvedValue({ ok: true, decision: 'approve' });

    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    await screen.findByTestId('kpi-health');

    // Toggle Presentation Mode (key P): sets larger typography class & hides dev chrome
    expect(screen.getByTestId('api-v2-dev-tag')).toBeInTheDocument();
    expect(screen.getByTestId('cockpit-tools-card')).toBeInTheDocument();
    await userEvent.keyboard('p');
    expect(document.documentElement.classList.contains('presentation-mode')).toBe(true);
    expect(screen.queryByTestId('cockpit-tools-card')).not.toBeInTheDocument();
    await userEvent.keyboard('p');
    expect(document.documentElement.classList.contains('presentation-mode')).toBe(false);

    // Launch Guided 3-Min Tour via key T
    await userEvent.keyboard('t');
    expect(screen.getByTestId('guided-tour')).toBeInTheDocument();
    expect(TOUR_STEPS).toHaveLength(8);

    // Step through every PS 4.5 stage cleanly with ] key and run key live actions without reload
    for (let idx = 0; idx < TOUR_STEPS.length; idx += 1) {
      expect(screen.getByTestId('tour-step-title')).toHaveTextContent(TOUR_STEPS[idx].title);
      expect(screen.getByTestId('tour-ps45-item')).toHaveTextContent('PS 4.5');

      if (TOUR_STEPS[idx].id === 'three_whatifs') {
        expect(await screen.findByTestId('whatif-panel')).toBeInTheDocument();
        await userEvent.click(screen.getByTestId('tour-action-btn'));
        await waitFor(() => expect(runWhatIfSpy.mock.calls.length).toBeGreaterThanOrEqual(4));
      } else if (TOUR_STEPS[idx].id === 'approval') {
        await screen.findByTestId('recommendation-card');
        await userEvent.click(screen.getByTestId('tour-action-btn'));
        await waitFor(() => expect(approveSpy).toHaveBeenCalled());
      } else if (TOUR_STEPS[idx].id === 'sensor_drift') {
        await userEvent.click(screen.getByTestId('tour-action-btn'));
        await waitFor(() => expect(injectSpy).toHaveBeenCalledWith('sensor_drift', { severity: 1.0 }));
      } else if (TOUR_STEPS[idx].id === 'evidence_page') {
        expect(await screen.findByTestId('evidence-page')).toBeInTheDocument();
      }

      if (idx < TOUR_STEPS.length - 1) {
        await userEvent.keyboard(']');
      }
    }

    await userEvent.click(screen.getByTestId('tour-finish-btn'));
    expect(screen.queryByTestId('guided-tour')).not.toBeInTheDocument();
  });
});
