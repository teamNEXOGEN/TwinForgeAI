import { api } from '../api.js';
import { usePolling } from '../hooks/usePolling.js';

export default function AgentTracePanel() {
  const { data } = usePolling(api.getAgents, 4000);
  const agents = data?.agents || [];

  return (
    <div className="card" data-testid="multi-agent-panel">
      <h2>
        <span>Multi-Agent Intelligence</span>
        <span className="pill info" style={{ textTransform: 'none', letterSpacing: 0 }}>
          <span className="dot" aria-hidden="true" />
          {data?.available ? '4-Agent Orchestrator' : 'Pipeline Mode'}
        </span>
      </h2>
      {!agents.length ? (
        <div className="muted">Connecting to agent orchestrator…</div>
      ) : (
        <div style={{ display: 'grid', gap: 8 }}>
          {agents.map((ag) => (
            <div key={ag.name} className="duty-item" style={{ border: '1px solid var(--border)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <strong style={{ fontSize: '0.84rem' }}>{ag.name}</strong>
                <span className={`badge ${ag.status === 'critical' ? 'critical' : ag.status === 'warning' || ag.status === 'degrading' ? 'warning' : 'normal'}`}>
                  {ag.status}
                </span>
              </div>
              <div className="muted" style={{ fontSize: '0.75rem' }}>{ag.role}</div>
              <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--text)', marginTop: 2 }}>{ag.summary}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
