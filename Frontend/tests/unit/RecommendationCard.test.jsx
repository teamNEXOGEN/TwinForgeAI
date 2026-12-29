import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../../src/api.js';
import * as reportUtils from '../../src/utils/report.js';
import RecommendationCard from '../../src/components/RecommendationCard.jsx';

const rec = {
  action: 'Schedule bearings maintenance within 72h',
  ai_action: 'SCHEDULE_REPAIR',
  urgency: 'warning',
  component: 'bearings',
  confidence: 0.85,
  explanation: ['Diagnosis: Bearing wear'],
  cost_if_ignored_usd: 9000,
  optimal_repair_at_h: 12,
  expected_cost_usd: 4500,
  act_by_hours: 12,
  top_factors: [
    { name: 'vibration', value: 4.8, unit: 'σ' },
    { name: 'bearing temp', value: 3.1, unit: 'σ' },
    { name: 'motor current', value: 1.4, unit: 'σ' },
  ],
  work_order: { id: 7, status: 'scheduled', component: 'bearings', due_in_hours: 12 },
};

afterEach(() => vi.restoreAllMocks());

it('renders decision rail with action, act-by countdown, top-3 factor bars, optimizer cost, work-order status, and audit export', async () => {
  vi.spyOn(api, 'getApprovalAudit').mockResolvedValue([{ id: 1, decision: 'approve', user: 'shift_engineer' }]);
  const dlSpy = vi.spyOn(reportUtils, 'downloadFile').mockImplementation(() => {});

  render(<RecommendationCard recommendation={rec} onDecide={() => {}} />);

  expect(screen.getByTestId('rec-action')).toHaveTextContent('bearings maintenance');
  expect(screen.getByTestId('act-by-countdown')).toHaveTextContent('Act within 12 h');
  expect(screen.getByTestId('top-factor-bars')).toHaveTextContent('vibration');
  expect(screen.getByTestId('optimizer-summary')).toHaveTextContent('Optimal window: 12h ($4,500)');
  expect(screen.getByText(/\$9,000/)).toBeInTheDocument();
  expect(screen.getByText('Diagnosis: Bearing wear')).toBeInTheDocument();
  expect(screen.getByTestId('work-order-created')).toHaveTextContent('WO #7: scheduled');

  await userEvent.click(screen.getByTestId('export-audit-btn'));
  await waitFor(() => expect(dlSpy).toHaveBeenCalledTimes(1));
  expect(dlSpy.mock.calls[0][0]).toMatch(/twinforge-approval-audit-.*\.json/);
});

it('shows waiting state', () => {
  render(<RecommendationCard recommendation={null} />);
  expect(screen.getByText(/Waiting/)).toBeInTheDocument();
});

it('shows matching title, badge, and work-order deadline for active, immediate, and null-RUL inspect recommendations', () => {
  const { rerender } = render(
    <RecommendationCard
      recommendation={{
        action: 'Schedule bearing maintenance within 16h',
        urgency: 'warning',
        component: 'bearing',
        confidence: 0.9,
        explanation: ['RUL tightening'],
        optimal_repair_at_h: 20,
        act_by_hours: 16,
        work_order: { id: 10, status: 'open', component: 'bearing', due_in_hours: 16 },
      }}
      onDecide={() => {}}
    />,
  );
  expect(screen.getByTestId('rec-action')).toHaveTextContent('within 16h');
  expect(screen.getByTestId('act-by-countdown')).toHaveTextContent('Act within 16 h');
  expect(screen.getByTestId('work-order-created')).toHaveTextContent('due in 16h');

  rerender(
    <RecommendationCard
      recommendation={{
        action: 'Act now — schedule bearing replacement immediately',
        urgency: 'critical',
        component: 'bearing',
        confidence: 0.95,
        explanation: ['RUL <= safety margin'],
        optimal_repair_at_h: 0,
        act_by_hours: 0,
        work_order: { id: 11, status: 'open', component: 'bearing', due_in_hours: 0 },
      }}
      onDecide={() => {}}
    />,
  );
  expect(screen.getByTestId('rec-action')).toHaveTextContent(/Act now/);
  expect(screen.getByTestId('act-by-countdown')).toHaveTextContent('Act now (0h)');
  expect(screen.getByTestId('work-order-created')).toHaveTextContent('due in 0h');

  rerender(
    <RecommendationCard
      recommendation={{
        action: 'Inspect bearing',
        urgency: 'warning',
        component: 'bearing',
        confidence: 0.8,
        explanation: ['RUL unavailable'],
        optimal_repair_at_h: 12,
        act_by_hours: null,
        work_order: { id: 12, status: 'open', component: 'bearing', due_in_hours: null },
      }}
      onDecide={() => {}}
    />,
  );
  expect(screen.getByTestId('rec-action')).toHaveTextContent('Inspect bearing');
  expect(screen.queryByTestId('act-by-countdown')).not.toBeInTheDocument();
  expect(screen.getByTestId('optimizer-summary')).not.toHaveTextContent('Optimal window:');
  expect(screen.getByTestId('work-order-created')).toHaveTextContent('inspect (no deadline)');
});
