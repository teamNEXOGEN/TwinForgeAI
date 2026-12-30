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
  await act(async () => { socketCb({ type: 'state', data: { tick: 1, status: 'normal', engine_mode: 'twinforge', is_fallback: false, speed: 1, playing: true } }); });
  await act(async () => { socketCb({ type: 'state', data: { tick: 1, status: 'normal', engine_mode: 'twinforge', is_fallback: false, speed: 1, playing: true } }); });
  await act(async () => { socketCb({ type: 'state', data: { tick: 2, status: 'warning', engine_mode: 'twinforge', is_fallback: false, speed: 1, playing: true } }); });
  expect(result.current.state.tick).toBe(2);
  expect(result.current.history).toHaveLength(2);
  expect(result.current.wsStatus).toBe('open');
  expect(result.current.stale).toBe(false);
});

it('reflects engine fallback and speed changes immediately even within the same tick without duplicating history', async () => {
  const { result } = renderHook(() => useTwinState());
  await act(async () => {
    socketCb({ type: 'state', data: { tick: 5, status: 'normal', engine_mode: 'twinforge', is_fallback: false, forecaster_loaded: true, speed: 1, playing: true } });
  });
  await act(async () => {
    socketCb({ type: 'state', data: { tick: 5, status: 'normal', engine_mode: 'fallback', is_fallback: true, forecaster_loaded: false, speed: 2, playing: true } });
  });
  expect(result.current.history).toHaveLength(1);
  expect(result.current.state.engine_mode).toBe('fallback');
  expect(result.current.state.is_fallback).toBe(true);
  expect(result.current.state.speed).toBe(2);
});

it('updates state immediately when scenario changes even on the same tick', async () => {
  const { result } = renderHook(() => useTwinState());
  await act(async () => {
    socketCb({ type: 'state', data: { tick: 1, episode: 0, scenario: 'normal_operation', status: 'normal', engine_mode: 'twinforge', is_fallback: false, speed: 1, playing: true } });
  });
  await act(async () => {
    socketCb({ type: 'state', data: { tick: 1, episode: 1, scenario: 'cavitation', status: 'warning', engine_mode: 'twinforge', is_fallback: false, speed: 1, playing: true } });
  });
  expect(result.current.state.scenario).toBe('cavitation');
  expect(result.current.state.status).toBe('warning');
});
