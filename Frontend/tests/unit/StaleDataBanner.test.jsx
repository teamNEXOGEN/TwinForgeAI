import { render, screen } from '@testing-library/react';
import StaleDataBanner from '../../src/components/StaleDataBanner.jsx';

it('is hidden when data is fresh', () => {
  render(<StaleDataBanner stale={false} />);
  expect(screen.queryByRole('alert')).toBeNull();
});
it('shows age when stale', () => {
  render(<StaleDataBanner stale ageMs={7400} />);
  expect(screen.getByRole('alert')).toHaveTextContent('7 s');
});
