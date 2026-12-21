import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DiagnosisPanel from '../../src/components/DiagnosisPanel.jsx';
import AgentTracePanel from '../../src/components/AgentTracePanel.jsx';
import WhatIfPanel from '../../src/components/WhatIfPanel.jsx';
import MetricsPanel from '../../src/components/MetricsPanel.jsx';
import { api } from '../../src/api.js';

afterEach(() => vi.restoreAllMocks());

describe('GITACVPS002 stepped-up UI capabilities', () => {
  it('renders causal fault propagation chain inside DiagnosisPanel', () => {
    render(
      <DiagnosisPanel
        diagnosis={{
          component: 'bearings',
          failure_mode: 'bearing_wear',
          label: 'Bearing wear',
          confidence: 0.91,
          sensor_fault: false,
          evidence: ['Vibration +2.4 mm/s vs expected'],
          causal_chain: ['bearings', 'impeller', 'casing'],
        }}
      />,
    );
    expect(screen.getByTestId('causal-chain')).toHaveTextContent('bearings');
    expect(screen.getByTestId('causal-chain')).toHaveTextContent('casing');
  });

  it('renders 4-agent Multi-Agent Intelligence trace from /api/agents', async () => {
    vi.spyOn(api, 'getAgents').mockResolvedValue({
      available: true,
      agents: [
        { name: 'DiagnosisAgent', role: 'Fault isolation', status: 'normal', summary: 'No active fault' },
        { name: 'PredictionAgent', role: 'CQR RUL', status: 'no_trend', summary: 'RUL 1200 h' },
        { name: 'SimulationAgent', role: 'What-if', status: 'ready', summary: 'Load 60%' },
        { name: 'MaintenanceAgent', role: 'Decision', status: 'normal', summary: 'Continue normal operation' },
      ],
    });
    render(<AgentTracePanel />);
    await waitFor(() => expect(screen.getByTestId('multi-agent-panel')).toHaveTextContent('DiagnosisAgent'));
    expect(screen.getByTestId('multi-agent-panel')).toHaveTextContent('4-Agent Orchestrator');
    expect(screen.getByTestId('multi-agent-panel')).toHaveTextContent('MaintenanceAgent');
  });

  it('supports component degradation and sensor disruption levers in WhatIfPanel', async () => {
    const onRun = vi.fn();
    render(<WhatIfPanel onRun={onRun} />);
    await userEvent.click(screen.getByRole('button', { name: 'Component wear (+35%)' }));
    expect(onRun).toHaveBeenCalledWith(
      expect.objectContaining({
        component: 'bearings',
        extra_damage_pct: 35,
        sensor_fault: 'none',
      }),
    );
  });

  it('renders held-out 9-fault benchmark & CQR calibration table in MetricsPanel', () => {
    render(
      <MetricsPanel
        metrics={{ samples: 20, precision: 1, recall: 0.95, f1: 0.974, false_alarm_rate: 0 }}
        benchmarks={{
          localization: { detected_faults: 9, correct_localizations: 9, accuracy: 1 },
          a1_monitoring: { bearing_wear: { f1: 0.993, false_alarms_per_day: 0, delay_min: 6 } },
          a2_prediction: { bearing_wear: { lead_time_h: 29.8, mae: 2.0, coverage: 1.0, brier_score: 0.061 } },
          latency: { sync_latency: { p95_ms: 95.7, target_ms: 1000 } },
        }}
      />,
    );
    expect(screen.getByTestId('heldout-benchmarks')).toHaveTextContent('Localization 9/9 (100%)');
    expect(screen.getByTestId('heldout-benchmarks')).toHaveTextContent('bearing_wear');
  });
});
