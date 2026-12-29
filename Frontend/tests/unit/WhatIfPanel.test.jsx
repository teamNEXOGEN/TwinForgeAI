import { render, screen, fireEvent, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import WhatIfPanel, { DEBOUNCE_MS } from '../../src/components/WhatIfPanel.jsx';

describe('WhatIfPanel', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('exposes all four primary levers and runs immediately on click', async () => {
    const onRun = vi.fn();
    render(<WhatIfPanel onRun={onRun} />);

    expect(screen.getByLabelText('Load change')).toBeInTheDocument();
    expect(screen.getByLabelText('Ambient change')).toBeInTheDocument();
    expect(screen.getByLabelText('Extra damage')).toBeInTheDocument();
    expect(screen.getByLabelText('Repair time')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Load change'), { target: { value: '20' } });
    fireEvent.change(screen.getByLabelText('Maintenance delay'), { target: { value: '7' } });
    await userEvent.click(screen.getByText('Run simulation'));
    expect(onRun).toHaveBeenCalledWith({ load_delta_pct: 20, ambient_delta_c: 0, delay_maintenance_days: 7 });
  });

  it('debounces lever changes by 250 ms and passes extra damage and repair time', () => {
    vi.useFakeTimers();
    const onRun = vi.fn();
    render(<WhatIfPanel onRun={onRun} />);

    fireEvent.change(screen.getByLabelText('Ambient change'), { target: { value: '12' } });
    fireEvent.change(screen.getByLabelText('Extra damage'), { target: { value: '25' } });
    fireEvent.change(screen.getByLabelText('Repair time'), { target: { value: '36' } });

    expect(onRun).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS - 20);
    });
    expect(onRun).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(25);
    });
    expect(onRun).toHaveBeenCalledTimes(1);
    expect(onRun).toHaveBeenCalledWith(
      expect.objectContaining({
        ambient_delta_c: 12,
        component: 'bearings',
        extra_damage_pct: 25,
        repair_at_h: 36,
      }),
    );
  });

  it('shows loading progress and error alert states cleanly', () => {
    const { rerender } = render(<WhatIfPanel onRun={() => {}} loading />);
    expect(screen.getByText('Running…')).toBeDisabled();
    expect(screen.getByTestId('whatif-updating-status')).toHaveTextContent('Running simulation…');

    rerender(<WhatIfPanel onRun={() => {}} error={new Error('Backend unreachable')} />);
    expect(screen.getByTestId('whatif-panel-error')).toHaveTextContent('Backend unreachable');
  });
});
