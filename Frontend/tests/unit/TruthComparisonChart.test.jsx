import { render, screen } from '@testing-library/react';
import TruthComparisonChart from '../../src/components/TruthComparisonChart.jsx';

it('shows MAE and band coverage summary and the evaluation-only notice', () => {
  const series = [{ tick: 1, truth_rul: 100, predicted_p50: 95, predicted_p10: 80, predicted_p90: 110 }];
  render(<TruthComparisonChart series={series} summary={{ mae_h: 12.5, coverage: 0.9, n: 1 }} />);
  expect(screen.getByTestId('truth-summary')).toHaveTextContent('MAE 12.5 h');
  expect(screen.getByTestId('truth-summary')).toHaveTextContent('90%');
  expect(screen.getByText(/never fed to the predictor/)).toBeInTheDocument();
});
it('shows an empty state without data', () => {
  render(<TruthComparisonChart series={[]} />);
  expect(screen.getByText(/No evaluation data yet/)).toBeInTheDocument();
});
