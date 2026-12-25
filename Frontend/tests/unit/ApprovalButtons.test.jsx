import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ApprovalButtons from '../../src/components/ApprovalButtons.jsx';

it('approves immediately and requires reason for reject and modify with action picker', async () => {
  const onDecide = vi.fn();
  render(<ApprovalButtons onDecide={onDecide} />);

  // Approve works cleanly without reason
  await userEvent.click(screen.getByText('Approve'));
  expect(onDecide).toHaveBeenNthCalledWith(1, 'approve');

  // Reject with empty reason shows validation error and blocks submission
  await userEvent.click(screen.getByText('Reject'));
  expect(screen.getByTestId('approval-validation-error')).toHaveTextContent(/reason is required/i);
  expect(onDecide).toHaveBeenCalledTimes(1);

  // Enter reason + pick override action -> Modify succeeds
  await userEvent.type(screen.getByLabelText('Engineer rationale note'), 'Verify bearing housing first');
  await userEvent.selectOptions(screen.getByLabelText('Override action'), 'INSPECT');
  await userEvent.click(screen.getByText('Modify'));
  expect(onDecide).toHaveBeenNthCalledWith(
    2,
    'modify',
    'Verify bearing housing first',
    expect.objectContaining({ new_action: 'INSPECT', reason: 'Verify bearing housing first' }),
  );

  // Reject with reason also succeeds
  await userEvent.click(screen.getByText('Reject'));
  expect(onDecide).toHaveBeenNthCalledWith(
    3,
    'reject',
    'Verify bearing housing first',
    expect.objectContaining({ reason: 'Verify bearing housing first' }),
  );
});

it('shows structured before/after audit result once decided', () => {
  render(
    <ApprovalButtons
      decision={{
        decision: 'modify',
        user: 'eng_01',
        reason: 'Inspect first',
        before_action: 'SCHEDULE_REPAIR',
        after_action: 'INSPECT',
        before_health: 0.62,
        after_health: 0.98,
      }}
    />,
  );
  expect(screen.getByTestId('approval-result')).toHaveTextContent('modify');
  expect(screen.getByTestId('approval-result')).toHaveTextContent('eng_01');
  expect(screen.getByTestId('approval-result')).toHaveTextContent('SCHEDULE_REPAIR → INSPECT');
  expect(screen.getByTestId('approval-result')).toHaveTextContent('62% → 98%');
  expect(screen.queryByText('Reject')).toBeNull();
});
