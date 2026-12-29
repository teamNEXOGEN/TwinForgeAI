import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { TwinContext } from '../../src/TwinContext.jsx';
import Dashboard from '../../src/pages/Dashboard.jsx';
import {
  COMPONENT_ORDER_V2,
  SIGNAL_META_V2,
  normalizeComponentsV2,
  normalizeSignalsV2,
  stateV1FromV2,
} from '../../src/utils/v2Adapter.js';
import { api } from '../../src/api.js';

vi.mock('@react-three/fiber', () => ({ Canvas: () => null, useFrame: () => {}, useThree: () => ({ camera: {} }) }));
vi.mock('@react-three/drei', () => ({ Edges: () => null, Html: () => null, OrbitControls: () => null }));

function makeSampleV2() {
  const components = COMPONENT_ORDER_V2.map((id) => ({
    id,
    health: id === 'bearing' ? 62 : id === 'suction_line' ? 98 : 94,
    index: id === 'bearing' ? 0.52 : id === 'impeller' ? 0.22 : 0.04,
    z: id === 'bearing' ? 4.4 : 0.4,
    alert: id === 'bearing',
    data_quality: id === 'suction_line' ? 'unknown' : id === 'wear_rings' ? 'reduced' : 'ok',
    rul: id === 'bearing'
      ? { p10: 18, p50: 28, p90: 42, reason: null }
      : { p10: null, p50: null, p90: null, reason: 'healthy' },
  }));

  const signals = SIGNAL_META_V2.map((s) => ({
    id: s.id,
    measured: s.id === 'vibration' ? 3.8 : 42.0,
    expected: s.id === 'vibration' ? 1.2 : 40.0,
    residual: s.id === 'vibration' ? 2.6 : 2.0,
    z: s.id === 'vibration' ? 4.5 : 0.6,
    quality: 'ok',
  }));

  return {
    tick: 42,
    scenario: 'bearing_wear',
    status: 'alert',
    status_reason: 'asset fault',
    pump_state: 'running',
    trip: null,
    twin_time: { iso: '2026-01-01T12:00:00Z', hours: 12.5 },
    speed: 30,
    playing: true,
    cycle_ms: 14.2,
    context: { load: 0.72, ambient: 29 },
    components,
    signals,
    diagnosis: {
      verdict: 'asset',
      top3: [
        { mode: 'bearing_wear', component: 'bearing', probability: 0.89 },
        { mode: 'cavitation', component: 'impeller', probability: 0.08 },
        { mode: 'overheating', component: 'motor', probability: 0.03 },
      ],
      causal_path: ['shaft', 'bearing', 'impeller'],
      faulty_sensors: [],
      reasons: ['Vibration +2.6 mm/s above expected envelope'],
    },
    risk_24h: { p: 0.44, lo: 0.31, hi: 0.58, calibrated: true },
  };
}

describe('API v2 Dashboard, 9-component tiles, 9-signal heatmap & shared selection', () => {
  afterEach(() => vi.restoreAllMocks());

  it('sorts all 9 components by risk descending and assigns state chips & sparklines', () => {
    const v2 = makeSampleV2();
    const sorted = normalizeComponentsV2(v2, [v2, v2]);
    expect(sorted).toHaveLength(9);
    expect(sorted[0].id).toBe('bearing');
    expect(sorted[0].chip.label).toBe('alert');
    expect(sorted[0].sparkline).toEqual([62, 62]);
    const suction = sorted.find((c) => c.id === 'suction_line');
    expect(suction.chip.label).toBe('no data');
    const wearRings = sorted.find((c) => c.id === 'wear_rings');
    expect(wearRings.chip.label).toBe('sensor-suspect');
    expect(normalizeSignalsV2(v2)).toHaveLength(9);
  });

  it('renders 9 component tiles, 9 signals table, 9-node graph, and propagates selection everywhere', async () => {
    const v2 = makeSampleV2();
    const v1 = stateV1FromV2(v2, {
      engine_mode: 'twinforge',
      forecaster_loaded: true,
      is_fallback: false,
      model_versions: { baseline: 'ridge_v2' },
    });

    vi.spyOn(api, 'getRecommendation').mockResolvedValue({
      action: 'Inspect radial bearing',
      urgency: 'soon',
      confidence: 0.89,
      component: 'bearing',
      explanation: ['Vibration elevated envelope'],
    });
    vi.spyOn(api, 'getFailureModes').mockResolvedValue({});

    let currentSelected = 'bearing';
    function Harness() {
      const [sel, setSel] = React.useState(currentSelected);
      currentSelected = sel;
      return (
        <TwinContext.Provider
          value={{
            state: v1,
            stateV2: v2,
            history: [v1, v1],
            historyV2: [v2, v2],
            healthMeta: { engine_mode: 'twinforge', forecaster_loaded: true },
            wsStatus: 'open',
            stale: false,
            lastUpdate: Date.now(),
            ageMs: 0,
            selectedComponent: sel,
            setSelectedComponent: setSel,
          }}
        >
          <MemoryRouter>
            <Dashboard />
          </MemoryRouter>
        </TwinContext.Provider>
      );
    }

    const React = await import('react');
    render(<Harness />);

    await waitFor(() => expect(screen.getAllByTestId(/^tile-/)).toHaveLength(9));
    const hero3d = screen.getByTestId('cockpit-hero-3d');
    const tilesCard = screen.getByTestId('component-tiles-card');
    expect(Boolean(hero3d.compareDocumentPosition(tilesCard) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
    expect(screen.getByTestId('signals-table').querySelectorAll('tbody tr')).toHaveLength(9);
    expect(screen.getByTestId('causal-graph-card')).toHaveTextContent('Causal fault trace (9 nodes)');

    // Click 'motor' tile -> selection propagates across Diagnosis, Recommendation, Causal Graph, KPI
    await userEvent.click(screen.getByTestId('tile-motor'));
    expect(screen.getByTestId('tile-motor')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('diagnosis-selected-comp')).toHaveTextContent('Motor');
    expect(screen.getByTestId('rec-selected-comp')).toHaveTextContent('Focus: Motor');
    expect(screen.getByTestId('node-motor')).toHaveAttribute('data-selected', 'true');
    expect(screen.getByTestId('signal-row-motor_temp')).toHaveAttribute('data-selected', 'true');

    // Click 'impeller' node in causal graph -> selects 'impeller'
    await userEvent.click(screen.getByTestId('node-impeller'));
    expect(screen.getByTestId('tile-impeller')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('diagnosis-selected-comp')).toHaveTextContent('Impeller');
  });
});
