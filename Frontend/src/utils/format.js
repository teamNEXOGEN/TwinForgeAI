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
