import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DiagnosisPanel from '../../src/components/DiagnosisPanel.jsx';
import AgentTracePanel from '../../src/components/AgentTracePanel.jsx';
import WhatIfPanel from '../../src/components/WhatIfPanel.jsx';
import MetricsPanel from '../../src/components/MetricsPanel.jsx';
import HydraulicCurveChart from '../../src/components/HydraulicCurveChart.jsx';
import WorkOrderDrawer from '../../src/components/WorkOrderDrawer.jsx';
import AnomalyAlerts from '../../src/components/AnomalyAlerts.jsx';
import ReplayTimeline from '../../src/components/ReplayTimeline.jsx';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';
import { api } from '../../src/api.js';

vi.mock('@react-three/fiber', () => ({ Canvas: () => null, useFrame: () => {}, useThree: () => ({ camera: {} }) }));
vi.mock('@react-three/drei', () => ({ Edges: () => null, Html: () => null, OrbitControls: () => null }));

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

  it('renders calm high-load envelope explanation when no fault is present', () => {
    render(<DiagnosisPanel diagnosis={null} highLoadNormal />);
    expect(screen.getByTestId('high-load-calm-banner')).toHaveTextContent(/expected range for current high load/i);
  });

  it('separates mechanical faults from sensor quality warnings in AnomalyAlerts', () => {
    render(
      <AnomalyAlerts
        alerts={[
          { id: 'bearing_wear-10', level: 'warning', message: 'Bearing wear developing in bearings' },
          { id: 'sensor_fault-12', level: 'warning', message: 'Sensor fault: vibration_mm_s stuck' },
        ]}
      />,
    );
    expect(screen.getByTestId('asset-fault-alerts')).toHaveTextContent('Bearing wear');
    expect(screen.getByTestId('sensor-quality-warnings')).toHaveTextContent('vibration_mm_s');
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

  it('supports component degradation, sensor disruption, and repair_at_h presets in WhatIfPanel', async () => {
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
    await userEvent.click(screen.getByRole('button', { name: 'Repair @ 24h' }));
    expect(onRun).toHaveBeenLastCalledWith(
      expect.objectContaining({
        repair_at_h: 24,
      }),
    );
  });

  it('renders held-out 9-fault benchmark, challenge scorecard, and model transparency in MetricsPanel', () => {
    render(
      <MetricsPanel
        metrics={{ samples: 20, precision: 1, recall: 0.95, f1: 0.974, false_alarm_rate: 0 }}
        benchmarks={{
          localization: { detected_faults: 9, correct_localizations: 9, accuracy: 1 },
          a1_monitoring: { bearing_wear: { f1: 0.993, false_alarms_per_day: 0, delay_min: 6 } },
          a2_prediction: { bearing_wear: { lead_time_h: 29.8, mae: 2.0, coverage: 1.0, brier_score: 0.061 } },
          latency: { sync_latency: { p95_ms: 95.7, target_ms: 1000 } },
          robustness: { passed: 5, total: 5 },
        }}
        trainingReport={{
          available: true,
          suction_pressure_note: 'Suction pressure operates within a tight healthy band (~1.8±0.03 bar).',
          report: {
            validation_metrics_per_signal: {
              suction_pressure: { val_mae: 0.0241, val_rmse: 0.03, val_r2: 0.5297, residual_sigma: 0.0302 },
            },
          },
        }}
      />,
    );
    expect(screen.getByTestId('challenge-scorecard')).toHaveTextContent('5/5');
    expect(screen.getByTestId('heldout-benchmarks')).toHaveTextContent('Localization 9/9 (100%)');
    expect(screen.getByTestId('model-transparency-card')).toHaveTextContent('0.5297');
  });

  it('renders HydraulicCurveChart, 2D P&ID fallback toggle, WorkOrderDrawer, and ReplayTimeline milestones', async () => {
    render(
      <HydraulicCurveChart
        telemetry={{ suction_pressure_bar: 1.8, discharge_pressure_bar: 5.9, flow_m3h: 138, speed_rpm: 2900 }}
        expected={{ suction_pressure_bar: 1.8, discharge_pressure_bar: 5.9, flow_m3h: 140 }}
      />,
    );
    expect(screen.getByTestId('hydraulic-curve-card')).toHaveTextContent('On Affinity Curve');

    render(<PumpSchematic components={[{ id: 'motor', health: 0.96, status: 'normal' }]} telemetry={{}} />);
    expect(screen.getByTestId('pump-3d-canvas-wrap')).toBeVisible();
    await userEvent.click(screen.getByTestId('toggle-view-mode'));
    expect(screen.getByTestId('pump-2d-pid')).toBeInTheDocument();
    expect(screen.getByTestId('toggle-view-mode')).toHaveTextContent('3D CAD View');
    await userEvent.click(screen.getByTestId('toggle-view-mode'));
    expect(screen.queryByTestId('pump-2d-pid')).not.toBeInTheDocument();
    expect(screen.getByTestId('pump-3d-canvas-wrap')).toBeVisible();
    expect(screen.getByTestId('toggle-view-mode')).toHaveTextContent('2D P&ID View');

    vi.spyOn(api, 'getMaintenance').mockResolvedValue([
      { id: 1, created_ts: 1700000000000, component: 'bearings', action: 'Inspect bearings', priority: 'high', status: 'open', due_in_hours: 72 },
    ]);
    vi.spyOn(api, 'updateWorkOrder').mockResolvedValue({});
    render(<WorkOrderDrawer open onClose={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('work-order-1')).toHaveTextContent('Inspect bearings'));
    await userEvent.click(screen.getByRole('button', { name: 'Complete' }));
    expect(api.updateWorkOrder).toHaveBeenCalledWith(1, { status: 'completed' });

    render(
      <ReplayTimeline
        history={[
          { tick: 1, status: 'normal', risk: 0.05, health_score: 0.98, scenario: 'normal_operation', telemetry: { vibration_mm_s: 1.8, flow_m3h: 130 } },
          { tick: 2, status: 'warning', risk: 0.42, health_score: 0.72, scenario: 'bearing_wear', telemetry: { vibration_mm_s: 3.1, flow_m3h: 120 } },
          { tick: 3, status: 'critical', risk: 0.85, health_score: 0.25, scenario: 'bearing_wear', telemetry: { vibration_mm_s: 5.4, flow_m3h: 95 } },
        ]}
      />,
    );
    expect(screen.getByTestId('timeline-milestones')).toHaveTextContent('Warning Issued · t=2');
    expect(screen.getByTestId('timeline-milestones')).toHaveTextContent('Critical Point · t=3');
  });
});
