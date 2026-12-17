import { render, screen, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import WhatIfPanel from '../../src/components/WhatIfPanel.jsx';

it('runs with the lever values', async () => {
  const onRun = vi.fn();
  render(<WhatIfPanel onRun={onRun} />);
  fireEvent.change(screen.getByLabelText('Load change'), { target: { value: '20' } });
  fireEvent.change(screen.getByLabelText('Maintenance delay'), { target: { value: '7' } });
  await userEvent.click(screen.getByText('Run simulation'));
  expect(onRun).toHaveBeenCalledWith({ load_delta_pct: 20, ambient_delta_c: 0, delay_maintenance_days: 7 });
});
it('disables run while loading', () => {
  render(<WhatIfPanel onRun={() => {}} loading />);
  expect(screen.getByText('Running…')).toBeDisabled();
});
