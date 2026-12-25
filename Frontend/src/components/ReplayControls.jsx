import { useEffect, useId, useState } from 'react';
import { api } from '../api.js';

/**
 * Replay controls supporting both live twin playback (`api.replay`) and controlled
 * historical failure time-scrubbing (`scrubber` + callback props).
 */
export default function ReplayControls({
  playing: playingProp = true,
  speed: speedProp = 1,
  onPlayPause,
  onSpeedChange,
  onReset,
  onStepPrev,
  onStepNext,
  scrubber = null,
  title = 'Replay controls',
}) {
  const [playing, setPlaying] = useState(playingProp);
  const [speed, setSpeed] = useState(speedProp);
  const [error, setError] = useState(null);
  const uid = useId();

  useEffect(() => setPlaying(playingProp), [playingProp]);
  useEffect(() => setSpeed(speedProp), [speedProp]);

  const send = async (action, body) => {
    setError(null);
    if (action === 'play' || action === 'pause') {
      if (onPlayPause) {
        onPlayPause(action === 'play');
        return;
      }
    } else if (action === 'speed' && onSpeedChange) {
      onSpeedChange(body?.speed);
      return;
    } else if (action === 'reset' && onReset) {
      onReset();
      return;
    }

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
      <h2>
        <span>{title}</span>
        {scrubber && (
          <span className="muted mono" style={{ textTransform: 'none', letterSpacing: 0 }} data-testid="replay-scrub-readout">
            {scrubber.currentLabel || `Step ${scrubber.index + 1}/${scrubber.max + 1}`}
          </span>
        )}
      </h2>

      {scrubber && (
        <div className="field" style={{ marginBottom: 10 }}>
          <label htmlFor={`${uid}-scrub`} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem' }}>
            <span>Time scrubber</span>
            <span className="mono">{scrubber.index + 1} / {scrubber.max + 1}</span>
          </label>
          <input
            id={`${uid}-scrub`}
            type="range"
            min={0}
            max={Math.max(0, scrubber.max)}
            step={1}
            value={Math.min(scrubber.index, Math.max(0, scrubber.max))}
            aria-label="Scrub historical replay time"
            aria-valuetext={scrubber.currentLabel || `Index ${scrubber.index}`}
            onChange={(e) => scrubber.onScrub?.(Number(e.target.value))}
            data-testid="replay-scrubber"
          />
        </div>
      )}

      <div className="btn-row">
        {onStepPrev && (
          <button
            type="button"
            className="btn"
            disabled={!scrubber || scrubber.index <= 0}
            onClick={onStepPrev}
            data-testid="replay-step-prev"
          >
            ◀ Step
          </button>
        )}
        <button type="button" className="btn" onClick={() => send(playing ? 'pause' : 'play')}>
          {playing ? 'Pause' : 'Play'}
        </button>
        {onStepNext && (
          <button
            type="button"
            className="btn"
            disabled={!scrubber || scrubber.index >= scrubber.max}
            onClick={onStepNext}
            data-testid="replay-step-next"
          >
            Step ▶
          </button>
        )}
        {[0.5, 1, 2, 5].map((s) => (
          <button
            key={s}
            type="button"
            className={`btn ${speed === s ? 'active' : ''}`}
            onClick={() => send('speed', { speed: s })}
          >
            {s}×
          </button>
        ))}
        <button type="button" className="btn danger" onClick={() => send('reset')}>Reset</button>
      </div>
      {error && <div className="alert critical" role="alert" style={{ marginTop: 8 }}>{error}</div>}
    </div>
  );
}
