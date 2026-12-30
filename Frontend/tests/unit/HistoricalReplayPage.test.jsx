import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import Replay from '../../src/pages/Replay.jsx';
import { api } from '../../src/api.js';
import { useTwin } from '../../src/TwinContext.jsx';

vi.mock('../../src/TwinContext.jsx', () => ({ useTwin: vi.fn() }));

const bearingReplay = {
  available: true,
  id: 'historical_failure_replay',
  label: 'Historical Bearing Failure (72h)',
  component: 'bearing',
  failure_timestamp: '2027-01-03T01:22:00',
  earliest_warning_timestamp: '2027-01-02T01:59:00',
  threshold_alarm_timestamp: '2027-01-02T09:29:00',
  threshold_alarm_signal: 'bearing_temp',
  threshold_alarm_value: 68.9,
  threshold_alarm_limit: 68.0,
  warning_lead_time_h: 23.38,
  earlier_than_threshold_h: 7.5,
  warned_earlier_callout: 'warned 7.5 h earlier than the threshold alarm',
  required_lead_time_h: 12.0,
  points: [
    {
      index: 0,
      tick: 1,
      timestamp: '2027-01-01T00:29:00',
      hours_since_start: 0.48,
      health: 99.1,
      degradation_index: 0.01,
      alert: false,
      threshold_alarm: false,
      earliest_warning: false,
      first_threshold_alarm: false,
      failure_point: false,
      status: 'normal',
      signals: { vibration: 2.1, bearing_temp: 40.2, motor_temp: 38.0 },
      truth_damage: 0.0,
      truth_failed: false,
      truth_rul_hours: 48.88,
    },
    {
      index: 1,
      tick: 2,
      timestamp: '2027-01-02T01:59:00',
      hours_since_start: 25.98,
      health: 81.4,
      degradation_index: 0.19,
      alert: true,
      threshold_alarm: false,
      earliest_warning: true,
      first_threshold_alarm: false,
      failure_point: false,
      status: 'warning',
      signals: { vibration: 3.6, bearing_temp: 56.4, motor_temp: 48.0 },
      truth_damage: 0.34,
      truth_failed: false,
      truth_rul_hours: 23.38,
    },
    {
      index: 2,
      tick: 3,
      timestamp: '2027-01-02T09:29:00',
      hours_since_start: 33.48,
      health: 58.2,
      degradation_index: 0.42,
      alert: true,
      threshold_alarm: true,
      earliest_warning: false,
      first_threshold_alarm: true,
      failure_point: false,
      status: 'warning',
      signals: { vibration: 4.6, bearing_temp: 68.9, motor_temp: 54.0 },
      truth_damage: 0.61,
      truth_failed: false,
      truth_rul_hours: 15.88,
    },
    {
      index: 3,
      tick: 4,
      timestamp: '2027-01-03T01:22:00',
      hours_since_start: 49.37,
      health: 12.0,
      degradation_index: 0.92,
      alert: true,
      threshold_alarm: true,
      earliest_warning: false,
      first_threshold_alarm: false,
      failure_point: true,
      status: 'critical',
      signals: { vibration: 6.1, bearing_temp: 78.4, motor_temp: 62.0 },
      truth_damage: 1.0,
      truth_failed: true,
      truth_rul_hours: 0.0,
    },
  ],
};

const cavitationReplay = {
  ...bearingReplay,
  id: 'cavitation',
  label: 'Impeller Cavitation Sequence (72h)',
  component: 'impeller',
  threshold_alarm_signal: 'suction_pressure',
  threshold_alarm_value: 1.05,
  threshold_alarm_limit: 1.1,
  warning_lead_time_h: 19.2,
  earlier_than_threshold_h: 11.25,
  warned_earlier_callout: 'warned 11.25 h earlier than the threshold alarm',
};

afterEach(() => vi.restoreAllMocks());

describe('Historical Failure Replay page', () => {
  it('selects a historical failure, scrubs time, marks earliest warning & threshold alarm, and displays computed callout', async () => {
    useTwin.mockReturnValue({ state: { playing: true, speed: 1, scenario: 'normal_operation' }, history: [] });
    vi.spyOn(api, 'getHistoricalFailures').mockResolvedValue([
      { id: 'historical_failure_replay', label: 'Historical Bearing Failure (72h)', component: 'bearing', available: true },
      { id: 'cavitation', label: 'Impeller Cavitation Sequence (72h)', component: 'impeller', available: true },
    ]);
    vi.spyOn(api, 'getHistoricalFailureReplay').mockImplementation(async (id) =>
      id === 'cavitation' ? cavitationReplay : bearingReplay,
    );
    vi.spyOn(api, 'getMaintenanceHistory').mockResolvedValue([]);

    render(<Replay />);

    // Renders earliest warning, fixed-threshold alarm, failure marker, and computed callout
    expect(await screen.findByTestId('early-warning-callout-text')).toHaveTextContent('warned 7.5 h earlier than the threshold alarm');
    expect(screen.getByTestId('marker-earliest-warning')).toHaveTextContent('25.98h');
    expect(screen.getByTestId('marker-threshold-alarm')).toHaveTextContent('33.48h');
    expect(screen.getByTestId('marker-failure-point')).toHaveTextContent('49.37h');
    expect(screen.getByTestId('historical-replay-chart')).toBeInTheDocument();

    // Scrubbing updates live inspected snapshot & truth overlay
    const scrubber = screen.getByTestId('replay-scrubber');
    fireEvent.change(scrubber, { target: { value: '3' } });
    expect(screen.getByTestId('replay-snapshot')).toHaveTextContent('49.37h');
    expect(screen.getByTestId('replay-snapshot')).toHaveTextContent('12.0%');
    expect(screen.getByTestId('replay-snapshot')).toHaveTextContent('100.0%');

    // Switching historical failure updates computed delta callout from server payload
    await userEvent.selectOptions(screen.getByTestId('historical-failure-select'), 'cavitation');
    await waitFor(() =>
      expect(screen.getByTestId('early-warning-callout-text')).toHaveTextContent('warned 11.25 h earlier than the threshold alarm'),
    );
  });
});
