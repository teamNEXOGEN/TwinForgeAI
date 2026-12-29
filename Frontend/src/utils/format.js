export function formatNumber(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '–';
  return Number(v).toFixed(digits);
}
export function formatPercent(v, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '–';
  return `${(Number(v) * 100).toFixed(digits)}%`;
}
export function formatHours(h) {
  if (h === null || h === undefined || Number.isNaN(Number(h))) return '–';
  const n = Number(h);
  if (n < 48) return `${n.toFixed(0)} h`;
  return `${(n / 24).toFixed(1)} d`;
}
export function formatTime(ts) {
  if (!ts) return '–';
  return new Date(ts).toLocaleTimeString();
}

/** Convert twin history snapshots to elapsed hours (`h`) from the first sample in buffer. */
export function historyElapsedHours(history = []) {
  if (!Array.isArray(history) || history.length === 0) return [];
  const parsed = history.map((h) => {
    const raw = h?.twin_clock || h?.twin_time?.iso || h?.timestamp;
    const ms = raw ? Date.parse(String(raw)) : NaN;
    return Number.isFinite(ms) ? ms : null;
  });
  const baseMs = parsed.find((m) => m !== null);
  const baseTick = typeof history[0]?.tick === 'number' ? history[0].tick : 0;
  return history.map((h, idx) => {
    const ms = parsed[idx];
    if (ms !== null && baseMs !== null && baseMs !== undefined) {
      return Number(((ms - baseMs) / 3600000).toFixed(2));
    }
    const tk = typeof h?.tick === 'number' ? h.tick - baseTick : idx;
    return Number((tk * 0.5).toFixed(2));
  });
}
