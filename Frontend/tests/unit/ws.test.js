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
});
