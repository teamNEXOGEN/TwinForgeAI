import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { computePumpHydraulics, signalResidual } from '../../src/utils/pumpMetrics.js';
import PumpSchematic from '../../src/components/PumpSchematic.jsx';
import WhatIfPanel from '../../src/components/WhatIfPanel.jsx';
import ApprovalButtons from '../../src/components/ApprovalButtons.jsx';

describe('pumpMetrics', () => {
  it('computes differential head, power and low-suction cavitation risk', () => {
    const hyd = computePumpHydraulics(
      { suction_pressure_bar: 0.9, discharge_pressure_bar: 5.1, flow_m3h: 90 },
      { suction_pressure_bar: 1.7, discharge_pressure_bar: 5.5, flow_m3h: 100 }
    );
    expect(hyd.deltaP).toBe(4.2);
    expect(hyd.headMeters).toBeCloseTo(42.8, 1);
    expect(hyd.hydraulicPowerKw).toBeCloseTo(10.5, 2);
    expect(hyd.npshStatus).toBe('Cavitation Risk');
    expect(hyd.npshTone).toBe('critical');
    expect(hyd.flowDeviationPct).toBe(-10);
  });

  it('computes signal residuals vs expected baseline', () => {
    const r = signalResidual({ vibration_mm_s: 4.0 }, { vibration_mm_s: 2.0 }, 'vibration_mm_s');
    expect(r.delta).toBe(2);
    expect(r.pct).toBe(100);
  });
});

describe('interactive pump components', () => {
  it('inspects subsystem checks when clicking schematic quick select', async () => {
    render(
      <PumpSchematic
        components={[{ id: 'impeller', status: 'warning', health: 0.62 }]}
        telemetry={{ flow_m3h: 82.4, suction_pressure_bar: 1.2, discharge_pressure_bar: 4.8 }}
        selectedId="impeller"
        onSelect={() => {}}
      />
    );
    expect(screen.getByTestId('subsystem-inspector')).toHaveTextContent('Centrifugal Impeller');
    expect(screen.getByTestId('subsystem-inspector')).toHaveTextContent('NPSH');
  });

  it('triggers preset simulations in WhatIfPanel', async () => {
    const onRun = vi.fn();
    render(<WhatIfPanel onRun={onRun} />);
    await userEvent.click(screen.getByRole('button', { name: 'Peak demand (+30% load)' }));
    expect(onRun).toHaveBeenCalledWith({ load_delta_pct: 30, ambient_delta_c: 0, delay_maintenance_days: 0 });
  });

  it('submits optional engineer note when entered in ApprovalButtons', async () => {
    const onDecide = vi.fn();
    render(<ApprovalButtons onDecide={onDecide} />);
    await userEvent.type(screen.getByLabelText('Engineer rationale note'), 'Inspect seal flush');
    await userEvent.click(screen.getByText('Approve'));
    expect(onDecide).toHaveBeenCalledWith('approve', 'Inspect seal flush');
  });
});
