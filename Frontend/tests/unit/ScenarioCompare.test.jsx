import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ScenarioCompare from '../../src/components/ScenarioCompare.jsx';

const base = { rul_hours: 180, risk: 0.32, downtime_hours: 6, cost_usd: 4200 };
const run = (id, load) => ({ id, baseline: base, inputs: { load_delta_pct: load, ambient_delta_c: 0, delay_maintenance_days: 0 }, result: { rul_hours: 100, risk: 0.5, downtime_hours: 10, cost_usd: 9000 }, recommendation: 'Schedule maintenance within 72 hours' });

it('shows an empty hint with no runs', () => {
  render(<ScenarioCompare runs={[]} />);
  expect(screen.getByText(/Pin to compare/)).toBeInTheDocument();
});
it('lists baseline plus pinned runs and supports remove/clear', async () => {
  const onRemove = vi.fn(); const onClear = vi.fn();
  render(<ScenarioCompare runs={[run('a', 20), run('b', 30)]} onRemove={onRemove} onClear={onClear} />);
  expect(screen.getByTestId('compare-row-baseline')).toBeInTheDocument();
  expect(screen.getByTestId('compare-row-a')).toHaveTextContent('+20% load');
  expect(screen.getByTestId('compare-row-b')).toHaveTextContent('+30% load');
  await userEvent.click(screen.getAllByText('✕')[0]);
  expect(onRemove).toHaveBeenCalledWith('a');
  await userEvent.click(screen.getByText('Clear all'));
  expect(onClear).toHaveBeenCalled();
});
