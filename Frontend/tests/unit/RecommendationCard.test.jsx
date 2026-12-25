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
