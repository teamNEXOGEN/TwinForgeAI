import { createStateSocket } from '../../src/ws.js';

class FakeWS {
  static instances = [];
  constructor(url) { this.url = url; FakeWS.instances.push(this); }
  close() { this.onclose?.(); }
}

beforeEach(() => { FakeWS.instances = []; vi.useFakeTimers(); });
afterEach(() => vi.useRealTimers());

describe('createStateSocket', () => {
  it('parses messages and reports status', () => {
    const onMessage = vi.fn(); const onStatus = vi.fn();
    createStateSocket({ url: 'ws://x', onMessage, onStatus, WebSocketImpl: FakeWS });
    const ws = FakeWS.instances[0];
    ws.onopen();
    ws.onmessage({ data: JSON.stringify({ type: 'state', data: { tick: 5 } }) });
    ws.onmessage({ data: 'not json' });
    expect(onStatus).toHaveBeenCalledWith('open');
    expect(onMessage).toHaveBeenCalledTimes(1);
    expect(onMessage).toHaveBeenCalledWith({ type: 'state', data: { tick: 5 } });
  });
  it('reconnects with backoff after close', () => {
    const sock = createStateSocket({ url: 'ws://x', onMessage: vi.fn(), WebSocketImpl: FakeWS });
    FakeWS.instances[0].onclose();
    expect(FakeWS.instances).toHaveLength(1);
    vi.advanceTimersByTime(1000);
    expect(FakeWS.instances).toHaveLength(2);
    sock.close();
    vi.advanceTimersByTime(20000);
    expect(FakeWS.instances).toHaveLength(2);
  });

  it('derives wss v2 URL from VITE_API_URL when VITE_WS_URL is unset', async () => {
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'https://twinforge-backend.onrender.com/');
    vi.stubEnv('VITE_WS_URL', '');
    try {
      const { createStateSocket: createFresh } = await import('../../src/ws.js');
      const sock = createFresh({ version: '2', onMessage: vi.fn(), WebSocketImpl: FakeWS });
      expect(FakeWS.instances[0].url).toMatch(/^wss:\/\/twinforge-backend\.onrender\.com\/ws\/v2\/state\?session_id=/);
      sock.close();
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it('normalizes bare Render hostname in VITE_API_URL to https/wss', async () => {
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'twinforge-backend.onrender.com');
    vi.stubEnv('VITE_WS_URL', '');
    try {
      const { API_URL } = await import('../../src/constants.js');
      const { createStateSocket: createFresh } = await import('../../src/ws.js');
      expect(API_URL).toBe('https://twinforge-backend.onrender.com');
      const sock = createFresh({ version: '2', onMessage: vi.fn(), WebSocketImpl: FakeWS });
      expect(FakeWS.instances[0].url).toMatch(/^wss:\/\/twinforge-backend\.onrender\.com\/ws\/v2\/state\?session_id=/);
      sock.close();
    } finally {
      vi.unstubAllEnvs();
    }
  });
});
