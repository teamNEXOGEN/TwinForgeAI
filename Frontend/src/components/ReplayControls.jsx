import { useEffect, useId, useState } from 'react';
import { api } from '../api.js';

/**
 * Replay controls supporting both live backend playback commands and historical timeline scrubbing.
 * A paused twin stops pushing state, so `playing`/`speed` cannot be learned
 * from the next WebSocket frame: apply the server's reply to each command immediately.
 */
export default function ReplayControls({
  title = 'Replay controls',
  playing: playingProp = true,
  speed: speedProp = 1,
  onPlayPause,
  onSpeedChange,
  onReset,
  onStepPrev,
  onStepNext,
  scrubber,
}) {
  const [playing, setPlaying] = useState(playingProp);
  const [speed, setSpeed] = useState(speedProp);
  const [error, setError] = useState(null);
  const scrubId = useId();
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

  const handleTogglePlay = () => {
    if (typeof onPlayPause === 'function') {
      onPlayPause(!playing);
      return;
    }
    send(playing ? 'pause' : 'play');
  };

  const handleSpeed = (s) => {
    if (typeof onSpeedChange === 'function') {
      onSpeedChange(s);
      return;
    }
    send('speed', { speed: s });
  };

  const handleReset = () => {
    if (typeof onReset === 'function') {
      onReset();
      return;
    }
    send('reset');
  };

  return (
    <div className="card">
      <h2>
        <span>{title}</span>
        {scrubber?.currentLabel && (
          <span className="muted" style={{ textTransform: 'none', letterSpacing: 0 }}>
            {scrubber.currentLabel}
          </span>
        )}
      </h2>
      <div className="btn-row">
        {typeof onStepPrev === 'function' && (
          <button
            type="button"
            className="btn"
            onClick={onStepPrev}
            disabled={scrubber ? scrubber.index <= 0 : false}
            aria-label="Previous step"
          >
            ◀ Prev
          </button>
        )}
        <button type="button" className="btn" onClick={handleTogglePlay}>
          {playing ? 'Pause' : 'Play'}
        </button>
        {typeof onStepNext === 'function' && (
          <button
            type="button"
            className="btn"
            onClick={onStepNext}
            disabled={scrubber ? scrubber.index >= scrubber.max : false}
            aria-label="Next step"
          >
            Next ▶
          </button>
        )}
        {[0.5, 1, 2, 5, 7].map((s) => (
          <button
            type="button"
            key={s}
            className={`btn ${speed === s ? 'active' : ''}`}
            onClick={() => handleSpeed(s)}
          >
            {s}×
          </button>
        ))}
        <button type="button" className="btn danger" onClick={handleReset}>
          Reset
        </button>
      </div>
      {scrubber && typeof scrubber.max === 'number' && scrubber.max > 0 && (
        <div style={{ marginTop: 12 }}>
          <label htmlFor={scrubId} className="muted" style={{ display: 'block', marginBottom: 4 }}>
            Time Scrubber (step {scrubber.index + 1} / {scrubber.max + 1})
          </label>
          <input
            id={scrubId}
            type="range"
            min={0}
            max={scrubber.max}
            step={1}
            value={Math.min(scrubber.index ?? 0, scrubber.max)}
            onChange={(e) => scrubber.onScrub?.(Number(e.target.value))}
            data-testid="replay-scrubber"
            style={{ width: '100%' }}
          />
        </div>
      )}
      {error && (
        <div className="alert critical" role="alert" style={{ marginTop: 8 }}>
          {error}
        </div>
      )}
    </div>
  );
}
