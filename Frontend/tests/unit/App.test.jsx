import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from '../../src/App.jsx';
import { api } from '../../src/api.js';

vi.mock('../../src/ws.js', () => ({ createStateSocket: ({ onStatus }) => { onStatus('open'); return { close() {} }; } }));

beforeEach(() => {
  vi.spyOn(api, 'getTelemetry').mockResolvedValue([]);
  vi.spyOn(api, 'getState').mockResolvedValue(null);
  vi.spyOn(api, 'getRecommendation').mockResolvedValue(null);
  vi.spyOn(api, 'getFailureModes').mockResolvedValue({});
  vi.spyOn(api, 'getEvents').mockResolvedValue([]);
  vi.spyOn(api, 'getGraph').mockResolvedValue({ nodes: [], edges: [] });
});
afterEach(() => vi.restoreAllMocks());

it('renders the shell and a loading state before data arrives', () => {
  render(<MemoryRouter><App /></MemoryRouter>);
  expect(screen.getByText('TwinForgeAI')).toBeInTheDocument();
  expect(screen.getByText('Dashboard')).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('Connecting');
});
it('shows 404 for unknown routes', () => {
  render(<MemoryRouter initialEntries={['/nope']}><App /></MemoryRouter>);
  expect(screen.getByText(/404/)).toBeInTheDocument();
});
