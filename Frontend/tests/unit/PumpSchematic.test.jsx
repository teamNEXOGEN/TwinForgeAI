import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';

vi.mock('@react-three/fiber', () => ({
  Canvas: () => null,
  useFrame: () => {},
}));
vi.mock('@react-three/drei', () => ({
  Edges: () => null,
  Environment: () => null,
  Html: () => null,
  OrbitControls: () => null,
}));

it('renders live telemetry in the holographic pump view', () => {
  render(
    <PumpSchematic
      telemetry={{
        suction_pressure_bar: 2.1,
        discharge_pressure_bar: 8.4,
        bearing_temp_c: 84.2,
        motor_current_a: 12.3,
      }}
      status="critical"
    />,
  );

  expect(screen.getByRole('img', { name: 'Holographic 3D centrifugal pump visualization' })).toBeInTheDocument();
  expect(screen.getByText('Suction pressure')).toBeInTheDocument();
  expect(screen.getByText(/2\.1/)).toBeInTheDocument();
  expect(screen.getByText(/84\.2/)).toBeInTheDocument();
});
