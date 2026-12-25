import { api, ApiError } from '../../src/api.js';

afterEach(() => vi.restoreAllMocks());

describe('api client', () => {
  it('GETs state', async () => {
    const spy = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({ tick: 1 }) });
    expect(await api.getState()).toEqual({ tick: 1 });
    expect(spy.mock.calls[0][0]).toBe('/api/state');
  });
  it('POSTs what-if params as JSON', async () => {
    const spy = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({}) });
    await api.runWhatIf({ load_delta_pct: 20 });
    const [url, opts] = spy.mock.calls[0];
    expect(url).toBe('/api/whatif');
    expect(opts.method).toBe('POST');
    expect(JSON.parse(opts.body)).toEqual({ load_delta_pct: 20 });
  });
  it('throws ApiError with server message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 400, statusText: 'Bad', json: async () => ({ error: 'unknown scenario' }) });
    await expect(api.injectScenario('x')).rejects.toMatchObject({ message: 'unknown scenario', status: 400 });
    await expect(api.injectScenario('x')).rejects.toBeInstanceOf(ApiError);
  });

  it('explains how to get a token when the server answers 401 and none is set', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 401, statusText: 'Unauthorized', json: async () => ({ error: 'Authentication required' }) });
    await expect(api.replay('speed', { speed: 7 })).rejects.toMatchObject({ status: 401, message: expect.stringContaining('VITE_API_TOKEN') });
  });
});
