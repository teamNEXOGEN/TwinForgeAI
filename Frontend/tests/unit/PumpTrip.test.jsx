import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { Header } from '../../src/components/Header.jsx';
import { useTwin } from '../../src/TwinContext.jsx';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';

vi.mock('../../src/TwinContext.jsx', () => ({ useTwin: vi.fn() }));
vi.mock('@react-three/fiber', () => ({ Canvas: () => null, useFrame: () => {}, useThree: () => ({ camera: {} }) }));
vi.mock('@react-three/drei', () => ({ Edges: () => null, Html: () => null, OrbitControls: () => null }));

const tripped = { status: 'critical', pump_state: 'tripped', scenario: 'bearing_wear', trip: { reason: 'Motor overload trip' } };

it('header shows Tripped instead of Critical when the pump has stopped', () => {
  useTwin.mockReturnValue({ state: tripped, wsStatus: 'open' });
  render(<MemoryRouter><Header /></MemoryRouter>);
  expect(screen.getByTestId('status-pill')).toHaveTextContent(/Tripped/);
});

it('header keeps the normal label while running', () => {
  useTwin.mockReturnValue({ state: { status: 'critical', pump_state: 'running', scenario: 'bearing_wear' }, wsStatus: 'open' });
  render(<MemoryRouter><Header /></MemoryRouter>);
  expect(screen.getByTestId('status-pill')).toHaveTextContent('Critical');
});

it('3D view shows a stopped badge only when tripped', () => {
  const { rerender } = render(<PumpSchematic components={[]} telemetry={{}} />);
  expect(screen.queryByTestId('pump-stopped-badge')).not.toBeInTheDocument();
  rerender(<PumpSchematic components={[]} telemetry={{}} tripped />);
  expect(screen.getByTestId('pump-stopped-badge')).toBeInTheDocument();
});

it('header and badge say shut down (not tripped) for a seal leak shutdown', () => {
  useTwin.mockReturnValue({ state: { ...tripped, scenario: 'seal_leakage', trip: { reason: 'Leak shutdown', kind: 'shutdown' } }, wsStatus: 'open' });
  render(<MemoryRouter><Header /></MemoryRouter>);
  expect(screen.getByTestId('status-pill')).toHaveTextContent(/Shut down/);
  render(<PumpSchematic components={[]} telemetry={{}} tripped tripKind="shutdown" />);
  expect(screen.getByTestId('pump-stopped-badge')).toHaveTextContent(/leak shutdown/);
});
