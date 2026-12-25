import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ReplayControls from '../../src/components/ReplayControls.jsx';
import { api } from '../../src/api.js';

afterEach(() => vi.restoreAllMocks());

it('flips Pause to Play from the server reply, without waiting for a state push', async () => {
  const spy = vi.spyOn(api, 'replay').mockResolvedValue({ ok: true, playing: false, speed: 1 });
  render(<ReplayControls playing speed={1} />);
  await userEvent.click(screen.getByText('Pause'));
  expect(spy).toHaveBeenCalledWith('pause', undefined);
  expect(await screen.findByText('Play')).toBeInTheDocument();
});
it('marks the chosen speed active', async () => {
  vi.spyOn(api, 'replay').mockResolvedValue({ ok: true, playing: true, speed: 2 });
  render(<ReplayControls playing speed={1} />);
  await userEvent.click(screen.getByText('2×'));
  expect(await screen.findByText('2×')).toHaveClass('active');
});
it('shows an error if the command fails', async () => {
  vi.spyOn(api, 'replay').mockRejectedValue(new Error('backend down'));
  render(<ReplayControls playing speed={1} />);
  await userEvent.click(screen.getByText('Pause'));
  expect(await screen.findByRole('alert')).toHaveTextContent('backend down');
});

it('offers a 7x speed that is sent to the backend', async () => {
  const spy = vi.spyOn(api, 'replay').mockResolvedValue({ ok: true, playing: true, speed: 7 });
  render(<ReplayControls playing speed={1} />);
  await userEvent.click(screen.getByText('7×'));
  expect(spy).toHaveBeenCalledWith('speed', { speed: 7 });
});
