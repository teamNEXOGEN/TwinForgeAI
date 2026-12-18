import { render, screen } from '@testing-library/react';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';

it('reflects component status on the schematic', () => {
  render(<PumpSchematic components={[{ id: 'bearings', status: 'critical' }, { id: 'motor', status: 'normal' }]} />);
  expect(screen.getByTestId('schematic-bearings')).toHaveAttribute('data-status', 'critical');
  expect(screen.getByTestId('schematic-motor')).toHaveAttribute('data-status', 'normal');
  expect(screen.getByRole('img')).toBeInTheDocument();
});
