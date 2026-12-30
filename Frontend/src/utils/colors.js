export const STATUS_COLORS = { normal: '#2fb67c', warning: '#f0a02b', critical: '#e5484d' };
export function statusColor(status) {
  return STATUS_COLORS[status] || '#8a94a6';
}
export function statusFromHealth(h) {
  if (h === null || h === undefined) return 'normal';
  return h < 0.35 ? 'critical' : h < 0.7 ? 'warning' : 'normal';
}
