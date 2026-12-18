import { NavLink } from 'react-router-dom';
import { useTwin } from '../TwinContext.jsx';
import { ASSET_META, SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';

export default function Header() {
  const { state, wsStatus } = useTwin();
  const link = ({ isActive }) => (isActive ? 'active' : '');
  return (
    <header className="header">
      <div className="brand">
        <img src="/logo_twinforgeai.svg" alt="" width="26" height="26" />
        <div>
          <div>TwinForgeAI</div>
          <div className="brand-sub">{ASSET_META.name} · {ASSET_META.id}</div>
        </div>
      </div>
      <nav className="nav" aria-label="Main">
        <NavLink to="/" end className={link}>Dashboard</NavLink>
        <NavLink to="/whatif" className={link}>What-If</NavLink>
        <NavLink to="/evaluation" className={link}>Evaluation</NavLink>
        <NavLink to="/replay" className={link}>Replay</NavLink>
      </nav>
      <div className="spacer" />
      <div className="header-meta">
        {state && <span className="muted">Scenario: {SCENARIO_LABELS[state.scenario] || state.scenario}</span>}
        {state && (
          <span className={`pill ${state.status}`} data-testid="status-pill">
            <span className="dot" aria-hidden="true" />
            {STATUS_LABELS[state.status]}
          </span>
        )}
        <span className={`pill ${wsStatus}`} data-testid="ws-pill">
          <span className="dot" aria-hidden="true" />
          {wsStatus === 'open' ? 'Live' : wsStatus}
        </span>
      </div>
    </header>
  );
}
