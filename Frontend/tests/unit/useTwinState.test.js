import { renderHook, act } from '@testing-library/react';
import { useTwinState } from '../../src/hooks/useTwinState.js';
import { api } from '../../src/api.js';

let socketCb;
vi.mock('../../src/ws.js', () => ({
  createStateSocket: ({ onMessage, onStatus }) => { socketCb = onMessage; onStatus('open'); return { close() {} }; },
}));

beforeEach(() => { vi.spyOn(api, 'getTelemetry').mockResolvedValue([]); vi.spyOn(api, 'getState').mockResolvedValue(null); });
afterEach(() => vi.restoreAllMocks());

it('accumulates state from websocket and ignores duplicate ticks', async () => {
  const { result } = renderHook(() => useTwinState());
  await act(async () => { socketCb({ type: 'state', data: { tick: 1, status: 'normal' } }); });
  await act(async () => { socketCb({ type: 'state', data: { tick: 1, status: 'normal' } }); });
  await act(async () => { socketCb({ type: 'state', data: { tick: 2, status: 'warning' } }); });
  expect(result.current.state.tick).toBe(2);
  expect(result.current.history).toHaveLength(2);
  expect(result.current.wsStatus).toBe('open');
  expect(result.current.stale).toBe(false);
});
