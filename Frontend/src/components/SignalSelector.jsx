import { SIGNALS } from '../constants.js';

export default function SignalSelector({ selected, onChange }) {
  return (
    <div className="sig-chips" role="group" aria-label="Select signal">
      {SIGNALS.map((s) => (
        <button key={s.key} className={`chip ${selected === s.key ? 'on' : ''}`} onClick={() => onChange(s.key)} aria-pressed={selected === s.key}>
          {s.label}
        </button>
      ))}
    </div>
  );
}
