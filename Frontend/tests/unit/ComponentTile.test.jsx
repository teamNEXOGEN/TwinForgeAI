import { render, screen } from '@testing-library/react';
import ComponentTile from '../../src/components/ComponentTile.jsx';

it('shows name, health percent and status class', () => {
  render(<ComponentTile component={{ id: 'bearings', name: 'Bearings', health: 0.42, status: 'warning' }} />);
  expect(screen.getByText('Bearings')).toBeInTheDocument();
  expect(screen.getByText('42%')).toBeInTheDocument();
  expect(screen.getByTestId('tile-bearings')).toHaveClass('warning');
});
