import { render, screen } from '@testing-library/react';
import Footer from '../../src/components/Footer.jsx';

it('shows the team copyright with the current year and the team logo', () => {
  render(<Footer />);
  const year = String(new Date().getFullYear());
  expect(screen.getByText(new RegExp(`© ${year} Team NeXOGeN`))).toBeInTheDocument();
  expect(screen.getByAltText('Team NeXOGeN logo')).toHaveAttribute('src', '/assets/nexogen_mark.png');
});

it('no longer shows the event, college or problem-statement pills', () => {
  render(<Footer />);
  expect(screen.queryByText(/CHAKRAVYUH/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/GITA Autonomous/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/GITACVPS/i)).not.toBeInTheDocument();
});
