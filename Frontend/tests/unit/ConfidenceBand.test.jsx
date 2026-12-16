import { render, screen } from '@testing-library/react';
import ConfidenceBand from '../../src/components/ConfidenceBand.jsx';

it('renders P10/P50/P90 labels', () => {
  render(<ConfidenceBand p10={20} p50={30} p90={40} />);
  expect(screen.getByText(/P10 20 h/)).toBeInTheDocument();
  expect(screen.getByText(/P50 30 h/)).toBeInTheDocument();
  expect(screen.getByText(/P90 40 h/)).toBeInTheDocument();
});
it('renders nothing without data', () => {
  const { container } = render(<ConfidenceBand />);
  expect(container).toBeEmptyDOMElement();
});
