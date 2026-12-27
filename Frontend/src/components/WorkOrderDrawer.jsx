import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { formatTime } from '../utils/format.js';

export default function WorkOrderDrawer({ open, onClose, triggerRefresh = 0 }) {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.getMaintenance();
      setOrders(Array.isArray(list) ? list : []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, triggerRefresh, load]);

  const transition = async (id, nextStatus) => {
    setBusyId(id);
    setError(null);
    try {
      await api.updateWorkOrder(id, { status: nextStatus });
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusyId(null);
    }
  };

  if (!open) return null;

  return (
    <section className="drawer-panel" aria-label="Maintenance work order queue" data-testid="work-order-drawer">
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 10 }}>
        <div>
          <h2 style={{ margin: 0 }}>Work Order Queue ({orders.length})</h2>
          <div className="muted" style={{ fontSize: '0.78rem' }}>Persisted SQLite maintenance workflow: open → in_progress → completed</div>
        </div>
        <div className="btn-row">
          <button type="button" className="btn" onClick={load} disabled={loading}>Refresh</button>
          <button type="button" className="btn" onClick={onClose}>Close drawer</button>
        </div>
      </div>

      {error && <div className="alert critical" role="alert" style={{ marginBottom: 8 }}>{error}</div>}
      {loading && orders.length === 0 && <div className="muted">Loading work orders…</div>}
      {!loading && orders.length === 0 && <div className="muted">No work orders dispatched yet. Use “Dispatch Work Order” on a recommendation.</div>}

      <div style={{ display: 'grid', gap: 8 }}>
        {orders.map((wo) => (
          <div key={wo.id} className="wo-row" data-testid={`work-order-${wo.id}`}>
            <div style={{ flex: '1 1 280px' }}>
              <div style={{ fontWeight: 600 }}>
                #{wo.id} · {wo.action}
              </div>
              <div className="muted mono" style={{ fontSize: '0.76rem' }}>
                {wo.component || 'pump'} · priority {wo.priority} · {wo.due_in_hours != null ? `due ${Number.isInteger(Number(wo.due_in_hours)) ? Number(wo.due_in_hours) : Number(wo.due_in_hours).toFixed(1)}h` : 'inspect (no deadline)'} · {formatTime(wo.created_ts)}
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className={`badge ${wo.status === 'completed' ? 'ok' : wo.status === 'in_progress' ? 'warning' : 'critical'}`}>
                {wo.status}
              </span>
              {wo.status === 'open' && (
                <button type="button" className="btn" disabled={busyId === wo.id} onClick={() => transition(wo.id, 'in_progress')}>
                  Start work
                </button>
              )}
              {wo.status !== 'completed' && (
                <button type="button" className="btn primary" disabled={busyId === wo.id} onClick={() => transition(wo.id, 'completed')}>
                  Complete
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
