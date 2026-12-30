function normalizeBaseUrl(raw, kind = 'http') {
  const val = (raw ?? '').trim().replace(/\/+$/, '');
  if (!val || val.startsWith('/') || /^(https?|wss?):\/\//i.test(val)) return val;
  const isLocal = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i.test(val);
  const proto = kind === 'ws' ? (isLocal ? 'ws' : 'wss') : (isLocal ? 'http' : 'https');
  return `${proto}://${val}`;
}

export const API_URL = normalizeBaseUrl(import.meta.env?.VITE_API_URL, 'http');
export const WS_URL = normalizeBaseUrl(import.meta.env?.VITE_WS_URL, 'ws');
export const STALE_MS = Number(import.meta.env?.VITE_STALE_MS || 5000);

export const ASSET_META = {
  id: 'PUMP-CW-01',
  name: 'Centrifugal Water Pump',
  ratedFlowM3h: 140,
  ratedHeadM: 42,
  ratedRpm: 2900,
};

export const SIGNALS = [
  { key: 'vibration_mm_s', label: 'Vibration', unit: 'mm/s' },
  { key: 'bearing_temp_c', label: 'Bearing temp', unit: '°C' },
  { key: 'motor_temp_c', label: 'Motor winding temp', unit: '°C' },
  { key: 'motor_current_a', label: 'Motor current', unit: 'A' },
  { key: 'discharge_pressure_bar', label: 'Discharge pressure', unit: 'bar' },
  { key: 'suction_pressure_bar', label: 'Suction pressure', unit: 'bar' },
  { key: 'flow_m3h', label: 'Flow', unit: 'm³/h' },
  { key: 'seal_leakage_ml_min', label: 'Seal leakage', unit: 'mL/min' },
  { key: 'speed_rpm', label: 'Shaft speed', unit: 'rpm' },
];

export const CORE_SCENARIOS = [
  'normal_operation',
  'high_load_normal',
  'bearing_wear',
  'cavitation',
  'overheating',
  'seal_leakage',
  'sensor_stuck',
  'sensor_dropout',
  'sensor_drift',
];

export const EXTENDED_SCENARIOS = [
  'suction_blockage',
  'shaft_misalignment',
  'coupling_looseness',
  'volute_erosion',
  'wear_ring_clearance',
];

export const SPECIAL_SCENARIOS = [
  'sudden_fault',
  'multi_fault',
  'extreme_weather',
  'historical_failure_replay',
];

export const SENSOR_FAULT_SCENARIOS = [
  'sensor_stuck',
  'sensor_dropout',
  'sensor_drift',
];

export const ALL_SCENARIOS = [
  'normal_operation',
  'high_load_normal',
  'extreme_weather',
  'historical_failure_replay',
  'bearing_wear',
  'cavitation',
  'overheating',
  'seal_leakage',
  'suction_blockage',
  'shaft_misalignment',
  'coupling_looseness',
  'volute_erosion',
  'wear_ring_clearance',
  'sudden_fault',
  'multi_fault',
  ...SENSOR_FAULT_SCENARIOS,
];

export const SCENARIO_LABELS = {
  normal_operation: 'Normal operation',
  high_load_normal: 'High load (normal)',
  extreme_weather: 'Extreme weather (+14 °C)',
  historical_failure_replay: 'Historical failure replay',
  bearing_wear: 'Bearing wear',
  cavitation: 'Cavitation',
  overheating: 'Overheating',
  seal_leakage: 'Seal leakage',
  sensor_stuck: 'Sensor stuck',
  sensor_dropout: 'Sensor dropout',
  sensor_drift: 'Sensor drift',
  suction_blockage: 'Suction blockage',
  shaft_misalignment: 'Shaft misalignment',
  coupling_looseness: 'Coupling looseness',
  volute_erosion: 'Volute erosion',
  wear_ring_clearance: 'Wear ring clearance',
  sudden_fault: 'Sudden fault (step)',
  multi_fault: 'Multi-fault (bearing + overheat)',
};

export const STATUS_LABELS = { normal: 'Healthy', warning: 'Warning', critical: 'Critical' };
