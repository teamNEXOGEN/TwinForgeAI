import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ApprovalButtons from '../../src/components/ApprovalButtons.jsx';

it('calls onDecide with the chosen decision', async () => {
  const onDecide = vi.fn();
  render(<ApprovalButtons onDecide={onDecide} />);
  await userEvent.click(screen.getByText('Approve'));
  await userEvent.click(screen.getByText('Reject'));
  expect(onDecide).toHaveBeenNthCalledWith(1, 'approve');
  expect(onDecide).toHaveBeenNthCalledWith(2, 'reject');
});
it('shows result once decided', () => {
  render(<ApprovalButtons decision={{ decision: 'approve' }} />);
  expect(screen.getByTestId('approval-result')).toHaveTextContent('approve');
  expect(screen.queryByText('Reject')).toBeNull();
});
