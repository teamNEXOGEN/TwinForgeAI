import { render, screen } from '@testing-library/react';
import Footer from '../../src/components/Footer.jsx';

it('shows the team copyright with the current year and the logo', () => {
  render(<Footer />);
  const year = String(new Date().getFullYear());
  expect(screen.getByText(new RegExp(`© ${year} Team Nexogen`))).toBeInTheDocument();
  expect(screen.getByAltText('TwinForgeAI logo')).toHaveAttribute('src', '/assets/logo_mark.png');
  expect(screen.getByText('CHAKRAVYUH 2.0')).toBeInTheDocument();
});
