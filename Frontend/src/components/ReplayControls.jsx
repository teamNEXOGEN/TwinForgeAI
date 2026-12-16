import { api } from '../api.js';

export default function ReplayControls({ playing = true, speed = 1 }) {
  return (
    <div className="card">
      <h2>Replay controls</h2>
      <div className="btn-row">
        <button className="btn" onClick={() => api.replay(playing ? 'pause' : 'play')}>{playing ? 'Pause' : 'Play'}</button>
        {[0.5, 1, 2, 5].map((s) => (
          <button key={s} className={`btn ${speed === s ? 'active' : ''}`} onClick={() => api.replay('speed', { speed: s })}>{s}×</button>
        ))}
        <button className="btn danger" onClick={() => api.replay('reset')}>Reset</button>
      </div>
    </div>
  );
}
