import { useEffect, useState } from 'react';
import { api } from '../api.js';

/**
 * Replay controls. A paused twin stops pushing state, so `playing`/`speed` cannot be learned
 * from the next WebSocket frame: apply the server's reply to each command immediately.
 */
export default function ReplayControls({ playing: playingProp = true, speed: speedProp = 1 }) {
  const [playing, setPlaying] = useState(playingProp);
  const [speed, setSpeed] = useState(speedProp);
  const [error, setError] = useState(null);
  useEffect(() => setPlaying(playingProp), [playingProp]);
  useEffect(() => setSpeed(speedProp), [speedProp]);

  const send = async (action, body) => {
    setError(null);
    try {
      const r = await api.replay(action, body);
      if (typeof r?.playing === 'boolean') setPlaying(r.playing);
      if (typeof r?.speed === 'number') setSpeed(r.speed);
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="card">
      <h2>Replay controls</h2>
      <div className="btn-row">
        <button className="btn" onClick={() => send(playing ? 'pause' : 'play')}>{playing ? 'Pause' : 'Play'}</button>
        {[0.5, 1, 2, 5, 7].map((s) => (
          <button key={s} className={`btn ${speed === s ? 'active' : ''}`} onClick={() => send('speed', { speed: s })}>{s}×</button>
        ))}
        <button className="btn danger" onClick={() => send('reset')}>Reset</button>
      </div>
      {error && <div className="alert critical" role="alert" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  );
}
