import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ScenarioInjector from '../../src/components/ScenarioInjector.jsx';
import { ApiError, api, getAuthToken, setAuthToken } from '../../src/api.js';

afterEach(() => {
  setAuthToken('');
  vi.restoreAllMocks();
});

it('injects the clicked scenario', async () => {
  const spy = vi.spyOn(api, 'injectScenario').mockResolvedValue({ ok: true });
  const onInjected = vi.fn();
  render(<ScenarioInjector current="normal_operation" onInjected={onInjected} />);
  await userEvent.click(screen.getByText('Bearing wear'));
  expect(spy).toHaveBeenCalledWith('bearing_wear');
  expect(onInjected).toHaveBeenCalledWith('bearing_wear');
});

it('shows an error when injection fails', async () => {
  vi.spyOn(api, 'injectScenario').mockRejectedValue(new Error('boom'));
  render(<ScenarioInjector current="normal_operation" />);
  await userEvent.click(screen.getByText('Cavitation'));
  expect(await screen.findByRole('alert')).toHaveTextContent('boom');
});

it('offers inline token unlock and retries scenario injection after 401', async () => {
  const spy = vi.spyOn(api, 'injectScenario')
    .mockRejectedValueOnce(new ApiError('Operator token needed', 401))
    .mockResolvedValueOnce({ ok: true });
  const onInjected = vi.fn();
  render(<ScenarioInjector current="normal_operation" onInjected={onInjected} />);
  await userEvent.click(screen.getByText('Sensor dropout'));
  expect(await screen.findByTestId('injector-token-unlock')).toBeInTheDocument();
  await userEvent.click(screen.getByTestId('injector-dev-token-btn'));
  expect(getAuthToken()).toBe('twinforge-operator-dev');
  expect(spy).toHaveBeenNthCalledWith(2, 'sensor_dropout');
  expect(onInjected).toHaveBeenCalledWith('sensor_dropout');
});
