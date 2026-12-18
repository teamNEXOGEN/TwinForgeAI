import { fireEvent, render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';

vi.mock('@react-three/fiber', () => ({ Canvas: () => null }));
vi.mock('@react-three/drei', () => ({ Html: () => null, OrbitControls: () => null }));

it('shows live pump context and lets the user select a subsystem', () => {
  const onSelect = vi.fn();
  render(
    <PumpSchematic
      components={[{ id: 'bearings', status: 'critical', health: 0.2 }]}
      telemetry={{ bearing_temp_c: 84.2 }}
      rootCause="bearings"
      onSelect={onSelect}
    />,
  );

  expect(screen.getByRole('img', { name: 'Interactive 3D centrifugal water pump schematic' })).toBeInTheDocument();
  expect(screen.getByText('Inspecting: Shaft Bearings')).toBeInTheDocument();
  expect(screen.getByText('critical · 20%')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Volute Casing' }));
  expect(onSelect).toHaveBeenCalledWith('casing');
});
