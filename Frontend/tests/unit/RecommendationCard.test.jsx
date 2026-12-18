import { render, screen } from '@testing-library/react';
import RecommendationCard from '../../src/components/RecommendationCard.jsx';

const rec = { action: 'Schedule bearings maintenance within 72h', urgency: 'warning', confidence: 0.8, explanation: ['Diagnosis: Bearing wear'], cost_if_ignored_usd: 9000 };

it('renders action, explanation and cost', () => {
  render(<RecommendationCard recommendation={rec} onDecide={() => {}} />);
  expect(screen.getByTestId('rec-action')).toHaveTextContent('bearings maintenance');
  expect(screen.getByText('Diagnosis: Bearing wear')).toBeInTheDocument();
  expect(screen.getByText(/\$9,000/)).toBeInTheDocument();
});
it('shows waiting state', () => {
  render(<RecommendationCard recommendation={null} />);
  expect(screen.getByText(/Waiting/)).toBeInTheDocument();
});
