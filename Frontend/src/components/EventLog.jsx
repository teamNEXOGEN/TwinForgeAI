import { usePolling } from '../hooks/usePolling.js';
import { api } from '../api.js';
import { formatTime } from '../utils/format.js';

export default function EventLog() {
  const { data } = usePolling(api.getEvents, 3000);
  return (
    <div className="card">
      <h2>Event log</h2>
      <div className="eventlog">
        {(!data || data.length === 0) && <div className="muted">No events yet.</div>}
        {data?.map((e, idx) => (
          <div key={`${e.ts}-${idx}`}>
            <span className="muted mono">{formatTime(e.ts)}</span>{' '}
            {e.message || `${e.kind || 'event'}${e.component ? `: ${e.component}` : ''}`}
          </div>
        ))}
      </div>
    </div>
  );
}
