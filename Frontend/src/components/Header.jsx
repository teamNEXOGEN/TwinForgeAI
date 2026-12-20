import { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useTwin } from '../TwinContext.jsx';
import { ASSET_META, SCENARIO_LABELS, STATUS_LABELS } from '../constants.js';

export function Header() {
  const { state, wsStatus } = useTwin();
  const [utcTime, setUtcTime] = useState(() => `${new Date().toISOString().slice(11, 19)} UTC`);

  useEffect(() => {
    const id = setInterval(() => {
      setUtcTime(`${new Date().toISOString().slice(11, 19)} UTC`);
    }, 1000);
    return () => clearInterval(id);
  }, []);

  const link = ({ isActive }) => (isActive ? 'active' : '');
  const tripped = state?.pump_state === 'tripped';
  const statusKey = state?.status || 'normal';
  const scenarioText = state ? (SCENARIO_LABELS[state.scenario] || state.scenario) : 'Normal operation';

  return (
    <header className="header tf-scan-grid">
      <div className="brand">
        <img src="/logo_twinforgeai.svg" alt="" width="28" height="28" />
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
        {state && <span className="muted">Scenario: {scenarioText}</span>}
        {state && (
          <span className={`pill ${statusKey}`} data-testid="status-pill">
            <span className="dot" aria-hidden="true" />
            {tripped ? (state.trip?.kind === 'shutdown' ? 'Shut down · pump stopped' : 'Tripped · pump stopped') : STATUS_LABELS[statusKey] || statusKey}
          </span>
        )}
        <span className={`pill ${wsStatus}`} data-testid="ws-pill">
          <span className="dot" aria-hidden="true" />
          {wsStatus === 'open' ? 'Live' : wsStatus}
        </span>
        <span className="muted mono" style={{ fontSize: '0.76rem' }}>{utcTime}</span>
      </div>
    </header>
  );
}

export default Header;
