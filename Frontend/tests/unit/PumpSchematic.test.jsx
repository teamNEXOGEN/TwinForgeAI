import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, vi } from 'vitest';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';

vi.mock('@react-three/fiber', () => ({
  Canvas: () => null,
  useFrame: () => {},
  useThree: () => ({ camera: {} }),
}));
vi.mock('@react-three/drei', () => ({
  Edges: () => null,
  Html: () => null,
  OrbitControls: () => null,
}));

beforeEach(() => window.localStorage.clear());

it('renders live telemetry, component pills, and subsystem inspector in the holographic pump view', async () => {
  const onSelect = vi.fn();
  render(
    <PumpSchematic
      components={[
        { id: 'motor', status: 'normal', health: 0.97 },
        { id: 'bearings', status: 'critical', health: 0.42 },
      ]}
      telemetry={{
        suction_pressure_bar: 2.1,
        discharge_pressure_bar: 8.4,
        bearing_temp_c: 84.2,
        motor_current_a: 12.3,
      }}
      status="critical"
      selectedId="motor"
      rulHours={240}
      onSelect={onSelect}
    />,
  );

  expect(screen.getByRole('img', { name: 'Holographic 3D centrifugal pump visualization' })).toBeInTheDocument();
  // labels are hidden until the user turns them on
  expect(screen.queryByText('Suction pressure')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /Show Labels: OFF/i }));
  expect(screen.getByText('Suction pressure')).toBeInTheDocument();
  expect(screen.getByText(/2\.1/)).toBeInTheDocument();
  expect(screen.getByText(/84\.2/)).toBeInTheDocument();
  expect(screen.getByTestId('subsystem-inspector')).toHaveTextContent('Drive Motor');
  expect(screen.getByTestId('subsystem-inspector')).toHaveTextContent('RUL: 10.0 d');

  await userEvent.click(screen.getByRole('tab', { name: 'Shaft Bearings' }));
  expect(onSelect).toHaveBeenCalledWith('bearings');

  await userEvent.click(screen.getByRole('button', { name: /Auto-Orbit: ON/i }));
  expect(screen.getByRole('button', { name: /Auto-Orbit: OFF/i })).toBeInTheDocument();

  await userEvent.click(screen.getByRole('button', { name: /3D Motion/i }));
  expect(screen.getByRole('button', { name: /Resume 3D Motion/i })).toBeInTheDocument();
});

it('hides the sensor labels by default, toggles them, and remembers the choice', async () => {
  const props = { components: [{ id: 'motor', status: 'normal', health: 0.97 }], telemetry: { suction_pressure_bar: 1.7, bearing_temp_c: 61.1 }, selectedId: 'motor' };
  const { unmount } = render(<PumpSchematic {...props} />);
  const btn = screen.getByTestId('toggle-labels');
  expect(btn).toHaveAttribute('aria-pressed', 'false');
  expect(screen.queryByText('Bearing temperature')).not.toBeInTheDocument();

  await userEvent.click(btn);
  expect(btn).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByText('Bearing temperature')).toBeInTheDocument();

  unmount();                                   // reopen: choice is remembered
  render(<PumpSchematic {...props} />);
  expect(screen.getByText('Bearing temperature')).toBeInTheDocument();

  await userEvent.click(screen.getByTestId('toggle-labels'));
  expect(screen.queryByText('Bearing temperature')).not.toBeInTheDocument();
});
