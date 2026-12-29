import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import ConfidenceBand from '../../src/components/ConfidenceBand.jsx';
import RiskRulChart from '../../src/components/RiskRulChart.jsx';
import MetricsPanel from '../../src/components/MetricsPanel.jsx';
import RecommendationCard from '../../src/components/RecommendationCard.jsx';
import Dashboard from '../../src/pages/Dashboard.jsx';
import { useTwin } from '../../src/TwinContext.jsx';
import { useRecommendation } from '../../src/hooks/useRecommendation.js';
import { api } from '../../src/api.js';

vi.mock('../../src/TwinContext.jsx', () => ({ useTwin: vi.fn() }));
vi.mock('../../src/hooks/useRecommendation.js', () => ({ useRecommendation: vi.fn() }));
vi.mock('@react-three/fiber', () => ({ Canvas: () => null, useFrame: () => {}, useThree: () => ({ camera: {} }) }));
vi.mock('@react-three/drei', () => ({ Edges: () => null, Html: () => null, OrbitControls: () => null }));

beforeEach(() => {
  vi.spyOn(api, 'getFailureModes').mockResolvedValue({});
  vi.spyOn(api, 'getGraph').mockResolvedValue({ nodes: [], edges: [] });
  vi.spyOn(api, 'getAgents').mockResolvedValue({ available: false, agents: [] });
  vi.spyOn(api, 'getScenarios').mockResolvedValue([]);
  vi.spyOn(api, 'getMaintenance').mockResolvedValue([]);
  vi.spyOn(api, 'getEvents').mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe('Honest null RUL, Calibrated badge, and Zero Numeric Fallback Displays', () => {
  it('renders Healthy, not estimable or No trend yet for null RUL, and supports RUL reliability modes', () => {
    const { rerender } = render(<ConfidenceBand p10={null} p50={null} p90={null} reason="healthy" />);
    expect(screen.getByTestId('rul-null-label')).toHaveTextContent('Healthy, not estimable');

    rerender(<RiskRulChart history={[]} rul={{ p10: null, p50: null, p90: null }} rulReason="no_trend" />);
    expect(screen.getByTestId('rul-null-label')).toHaveTextContent('No trend yet');

    rerender(
      <ConfidenceBand
        p10={null}
        p50={null}
        p90={null}
        reason="not_reliable"
        display_mode="withheld"
        reliable={false}
        out_of_envelope_score={1.92}
      />,
    );
    expect(screen.getByTestId('rul-not-reliable-label')).toHaveTextContent('RUL not reliable');
    expect(screen.getByTestId('rul-not-reliable-label')).toHaveTextContent('1.92');

    rerender(
      <ConfidenceBand
        p10={18.5}
        p50={null}
        p90={null}
        reason="beyond_training_range"
        display_mode="lower_bound"
        reliable
      />,
    );
    expect(screen.getByTestId('rul-lower-bound-label')).toHaveTextContent(/RUL .*19 h.*lower bound/i);

    rerender(
      <ConfidenceBand
        p10={null}
        p50={null}
        p90={null}
        reason="beyond_training_range"
        display_mode="trend"
        rate_per_h={0.0055}
        reliable
      />,
    );
    expect(screen.getByTestId('rul-trend-only-label')).toHaveTextContent('+0.55%/h');

    rerender(<ConfidenceBand p10={8} p25={14} p50={20} p90={42} widening_factor={1.65} />);
    expect(screen.getByTestId('confidence-band')).toHaveTextContent('Widened ×1.65');
  });

  it('shows Calibrated badge only when backend confirms calibrated 24h risk and non-fallback engine', () => {
    useRecommendation.mockReturnValue({ recommendation: null, decide: vi.fn(), pending: false, decision: null });

    useTwin.mockReturnValue({
      state: {
        tick: 5,
        status: 'normal',
        scenario: 'normal_operation',
        pump_state: 'running',
        health_score: 0.97,
        anomaly_score: 0.12,
        risk: 0.04,
        risk_24h: 0.02,
        forecaster_loaded: true,
        is_fallback: false,
        engine_mode: 'twinforge',
        rul_hours: { p10: null, p50: null, p90: null },
        rul_reason: 'healthy',
        telemetry: { load_pct: 60, ambient_temp_c: 28, speed_rpm: 2900, flow_m3h: 120, suction_pressure_bar: 1.8 },
        expected: {},
        quality: {},
        components: [],
        alerts: [],
      },
      history: [],
      stale: false,
      ageMs: 100,
    });

    const { rerender } = render(<MemoryRouter><Dashboard /></MemoryRouter>);
    expect(screen.getByTestId('calibrated-risk-badge')).toHaveTextContent('Calibrated');
    expect(screen.queryByTestId('uncalibrated-risk-badge')).not.toBeInTheDocument();
    expect(screen.getAllByTestId('rul-null-label')[0]).toHaveTextContent('Healthy, not estimable');

    useTwin.mockReturnValue({
      state: {
        tick: 6,
        status: 'normal',
        scenario: 'normal_operation',
        pump_state: 'running',
        health_score: 0.95,
        anomaly_score: 0.2,
        risk: 0.18,
        risk_24h: null,
        forecaster_loaded: false,
        is_fallback: true,
        engine_mode: 'fallback',
        rul_hours: { p10: null, p50: null, p90: null },
        rul_reason: 'no_trend',
        telemetry: { load_pct: 60, ambient_temp_c: 28, speed_rpm: 2900, flow_m3h: 120, suction_pressure_bar: 1.8 },
        expected: {},
        quality: {},
        components: [],
        alerts: [],
      },
      history: [],
      stale: false,
      ageMs: 100,
    });
    rerender(<MemoryRouter><Dashboard /></MemoryRouter>);
    expect(screen.queryByTestId('calibrated-risk-badge')).not.toBeInTheDocument();
    expect(screen.getByTestId('uncalibrated-risk-badge')).toHaveTextContent(/uncalibrated/i);
  });

  it('does not fabricate numeric averages or costs when metrics or expected_cost_usd are null', () => {
    render(
      <MetricsPanel
        metrics={{ samples: 0, precision: null, recall: null, f1: null, false_alarm_rate: null }}
        benchmarks={{
          a1_monitoring: { healthy: { f1: null, false_alarms_per_day: null } },
          a2_prediction: { healthy: { mae: null, coverage: null } },
          localization: {},
        }}
      />,
    );
    expect(screen.getByTestId('challenge-scorecard')).toHaveTextContent('– F1');
    expect(screen.getByTestId('challenge-scorecard')).toHaveTextContent('– MAE');

    render(
      <RecommendationCard
        recommendation={{
          action: 'Inspect pump',
          urgency: 'warning',
          confidence: 0.85,
          explanation: ['Vibration rising'],
          optimal_repair_at_h: 12,
          expected_cost_usd: null,
        }}
      />,
    );
    expect(screen.getByText(/Optimal window: 12h/)).not.toHaveTextContent('$0');
  });
});
