import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../../src/api.js';
import WhatIf from '../../src/pages/WhatIf.jsx';

const makeResponse = (load = 0) => ({
  inputs: {
    load_delta_pct: load,
    ambient_delta_c: 0,
    delay_maintenance_days: 0,
    component: 'bearings',
    extra_damage_pct: 0,
    sensor_fault: 'none',
    repair_at_h: load ? 24 : null,
  },
  baseline: { rul_hours: 42.0, risk: 0.25, downtime_hours: 10.5, cost_usd: 15150 },
  result: {
    rul_hours: load ? 28.0 : 42.0,
    risk: load ? 0.55 : 0.25,
    downtime_hours: load ? 15.9 : 10.5,
    cost_usd: load ? 28290 : 15150,
  },
  rul_reason: 'degrading',
  downtime_avoided_h: load ? 8.1 : 13.5,
  net_savings_usd: load ? 19710 : 32850,
  recommendation: load ? 'Schedule bearings maintenance within 72 hours' : 'Continue monitoring',
  factors: [{ name: 'Operating load', weight: load ? 0.3 : 0.0 }],
  trajectory: [
    { day: 0, baseline_risk: 0.25, scenario_risk: load ? 0.55 : 0.25, risk_min: 0.2, risk_max: 0.65 },
    { day: 1, baseline_risk: 0.35, scenario_risk: load ? 0.68 : 0.35, risk_min: 0.3, risk_max: 0.78 },
  ],
  sensitivity_band: {
    load_exponents: [2, 3, 4],
    ambient_rates_per_degC: [0.01, 0.02, 0.03],
    baseline_params: { load_exponent: 3, ambient_rate_per_degC: 0.02 },
    risk: { min: 0.42, baseline: 0.55, max: 0.69 },
    rul_hours: { min: 21.0, baseline: 28.0, max: 35.0 },
    hours_to_limit: { min: 18, baseline: 24, max: 31 },
    peak_index: { min: 0.8, baseline: 1.0, max: 1.2 },
    downtime_hours: { min: 13.0, baseline: 15.9, max: 18.5 },
    cost_usd: { min: 21000, baseline: 28290, max: 34500 },
    cases: [],
  },
  optimizer_curve: {
    optimal_repair_at_h: 16,
    chosen_repair_at_h: load ? 24 : null,
    lead_time_h: 12,
    points: [
      { repair_at_h: 0, expected_cost_usd: 4200, expected_downtime_h: 6.0, failure_probability: 0.0, within_lead_time: true },
      { repair_at_h: 16, expected_cost_usd: 5400, expected_downtime_h: 6.5, failure_probability: 0.025, within_lead_time: false },
      { repair_at_h: 24, expected_cost_usd: 11200, expected_downtime_h: 8.7, failure_probability: 0.145, within_lead_time: false },
    ],
  },
  assumptions: [
    'degradation rate scales with load^3.0',
    '+2% rate per +1 degC',
    'failure probabilities estimated via 1000 Monte Carlo trajectories from calibrated RUL distribution',
  ],
  compute_ms: 8.4,
});

afterEach(() => vi.restoreAllMocks());

describe('WhatIf page', () => {
  it('displays sensitivity band, optimizer curve, and assumptions immediately without clicking', async () => {
    vi.spyOn(api, 'runWhatIf').mockResolvedValue(makeResponse(0));

    render(<WhatIf />);

    await waitFor(() => expect(screen.getByTestId('whatif-result')).toBeInTheDocument());
    expect(screen.getByTestId('whatif-sensitivity')).toHaveTextContent('Sensitivity band');
    expect(screen.getByTestId('whatif-assumptions')).toHaveTextContent('Monte Carlo trajectories');
    expect(screen.getByTestId('optimizer-curve-card')).toHaveTextContent('Optimal window: 16h');
    expect(screen.getByTestId('whatif-chart')).toBeInTheDocument();
  });

  it('updates decision rail deltas on scenario click and pins up to 4 scenarios', async () => {
    const spy = vi.spyOn(api, 'runWhatIf')
      .mockResolvedValueOnce(makeResponse(0))
      .mockResolvedValueOnce(makeResponse(30));

    render(<WhatIf />);
    await waitFor(() => expect(screen.getByTestId('whatif-result')).toBeInTheDocument());

    await userEvent.click(screen.getByRole('button', { name: 'Peak demand (+30% load)' }));
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2));

    expect(screen.getByTestId('whatif-result')).toHaveTextContent('+5.4h');
    expect(screen.getByTestId('whatif-result')).toHaveTextContent('+$13,140');
    expect(screen.getByTestId('optimizer-curve-card')).toHaveTextContent('Chosen repair: 24h');

    await userEvent.click(screen.getByRole('button', { name: 'Pin to compare' }));
    expect(screen.getByText(/Scenario comparison \(1\/4 pinned\)/)).toBeInTheDocument();
    expect(screen.getByTestId('compare-table')).toBeInTheDocument();
  });
});
