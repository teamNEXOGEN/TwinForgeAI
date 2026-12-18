export const API_URL = import.meta.env?.VITE_API_URL ?? '';
export const WS_URL = import.meta.env?.VITE_WS_URL || '';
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
  { key: 'motor_current_a', label: 'Motor current', unit: 'A' },
  { key: 'discharge_pressure_bar', label: 'Discharge pressure', unit: 'bar' },
  { key: 'suction_pressure_bar', label: 'Suction pressure', unit: 'bar' },
  { key: 'flow_m3h', label: 'Flow', unit: 'm³/h' },
  { key: 'speed_rpm', label: 'Shaft speed', unit: 'rpm' },
];

export const SCENARIO_LABELS = {
  normal_operation: 'Normal operation',
  high_load_normal: 'High load (normal)',
  bearing_wear: 'Bearing wear',
  cavitation: 'Cavitation',
  overheating: 'Overheating',
  seal_leakage: 'Seal leakage',
  sensor_stuck: 'Sensor stuck',
  sensor_dropout: 'Sensor dropout',
  sensor_drift: 'Sensor drift',
};

export const STATUS_LABELS = { normal: 'Healthy', warning: 'Warning', critical: 'Critical' };
