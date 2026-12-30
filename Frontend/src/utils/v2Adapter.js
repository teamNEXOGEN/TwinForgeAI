/**
 * Adapter & canonical profile metadata for API v2 (9 components, 9 health signals).
 * Zero synthetic numeric defaults: missing/uncomputable fields stay null.
 */

export const COMPONENT_META_V2 = {
  motor: {
    id: 'motor',
    label: 'Motor',
    schematicId: 'motor',
    primarySignal: 'motor_temp',
    signals: ['motor_temp', 'motor_current', 'rpm'],
    feeds: ['coupling'],
  },
  coupling: {
    id: 'coupling',
    label: 'Coupling',
    schematicId: 'bearings',
    primarySignal: 'vibration',
    signals: ['vibration', 'rpm'],
    feeds: ['shaft'],
  },
  shaft: {
    id: 'shaft',
    label: 'Shaft',
    schematicId: 'bearings',
    primarySignal: 'vibration',
    signals: ['vibration', 'rpm'],
    feeds: ['bearing', 'impeller', 'mechanical_seal'],
  },
  bearing: {
    id: 'bearing',
    label: 'Bearing',
    schematicId: 'bearings',
    primarySignal: 'bearing_temp',
    signals: ['vibration', 'bearing_temp'],
    feeds: [],
  },
  impeller: {
    id: 'impeller',
    label: 'Impeller',
    schematicId: 'impeller',
    primarySignal: 'suction_pressure',
    signals: ['suction_pressure', 'discharge_pressure', 'flow_rate', 'vibration'],
    feeds: ['volute_casing', 'wear_rings'],
  },
  volute_casing: {
    id: 'volute_casing',
    label: 'Volute Casing',
    schematicId: 'casing',
    primarySignal: 'discharge_pressure',
    signals: ['discharge_pressure', 'flow_rate'],
    feeds: [],
  },
  wear_rings: {
    id: 'wear_rings',
    label: 'Wear Rings',
    schematicId: 'casing',
    primarySignal: 'flow_rate',
    signals: ['flow_rate', 'discharge_pressure', 'rpm'],
    feeds: [],
  },
  mechanical_seal: {
    id: 'mechanical_seal',
    label: 'Mechanical Seal',
    schematicId: 'seal',
    primarySignal: 'seal_leakage',
    signals: ['discharge_pressure', 'flow_rate', 'seal_leakage'],
    feeds: [],
  },
  suction_line: {
    id: 'suction_line',
    label: 'Suction Line',
    schematicId: 'impeller',
    primarySignal: 'suction_pressure',
    signals: ['suction_pressure', 'flow_rate'],
    feeds: ['impeller'],
  },
};

export const COMPONENT_ORDER_V2 = Object.keys(COMPONENT_META_V2);

export const SCHEMATIC_TO_V2_DEFAULT = {
  motor: 'motor',
  bearings: 'bearing',
  impeller: 'impeller',
  seal: 'mechanical_seal',
  casing: 'volute_casing',
};

export const SIGNAL_META_V2 = [
  { id: 'vibration', v1Key: 'vibration_mm_s', label: 'Vibration', unit: 'mm/s' },
  { id: 'bearing_temp', v1Key: 'bearing_temp_c', label: 'Bearing temp', unit: '°C' },
  { id: 'motor_temp', v1Key: 'motor_temp_c', label: 'Motor temp', unit: '°C' },
  { id: 'suction_pressure', v1Key: 'suction_pressure_bar', label: 'Suction pressure', unit: 'bar' },
  { id: 'discharge_pressure', v1Key: 'discharge_pressure_bar', label: 'Discharge pressure', unit: 'bar' },
  { id: 'flow_rate', v1Key: 'flow_m3h', label: 'Flow rate', unit: 'm³/h' },
  { id: 'rpm', v1Key: 'speed_rpm', label: 'Shaft speed', unit: 'rpm' },
  { id: 'motor_current', v1Key: 'motor_current_a', label: 'Motor current', unit: 'A' },
  { id: 'seal_leakage', v1Key: 'seal_leakage_ml_min', label: 'Seal leakage', unit: 'mL/min' },
];

export const SIGNAL_META_BY_ID = Object.fromEntries(SIGNAL_META_V2.map((s) => [s.id, s]));

export const PUMP_GRAPH_V2 = {
  nodes: COMPONENT_ORDER_V2.map((id) => ({ id, label: COMPONENT_META_V2[id].label })),
  edges: [
    { from: 'motor', to: 'coupling', label: 'torque' },
    { from: 'coupling', to: 'shaft', label: 'drive' },
    { from: 'shaft', to: 'bearing', label: 'support' },
    { from: 'shaft', to: 'impeller', label: 'rotation' },
    { from: 'shaft', to: 'mechanical_seal', label: 'sealing' },
    { from: 'suction_line', to: 'impeller', label: 'suction' },
    { from: 'impeller', to: 'volute_casing', label: 'head' },
    { from: 'impeller', to: 'wear_rings', label: 'clearance' },
  ],
};

export function componentStateChip(comp) {
  const dq = comp?.data_quality;
  if (dq === 'unknown') {
    return { key: 'no_data', label: 'no data', tone: 'warning' };
  }
  if (dq === 'reduced') {
    return { key: 'sensor_suspect', label: 'sensor-suspect', tone: 'warning' };
  }
  if (comp?.role === 'secondary') {
    return { key: 'secondary', label: 'possibly affected', tone: 'muted' };
  }
  if (comp?.role === 'primary' || comp?.alert || comp?.status === 'critical' || (typeof comp?.index === 'number' && comp.index >= 0.30)) {
    const isCrit = comp?.status === 'critical' || (typeof comp?.index === 'number' && comp.index >= 0.70);
    return { key: 'alert', label: 'alert', tone: isCrit ? 'critical' : 'warning' };
  }
  return { key: 'normal', label: 'normal', tone: 'ok' };
}

const ROLE_ORDER = { primary: 0, secondary: 1, healthy: 2 };

export function normalizeComponentsV2(stateV2, historyV2 = []) {
  const rawList = Array.isArray(stateV2?.components) ? stateV2.components : [];
  if (!rawList.length) return [];

  const sparkMap = {};
  for (const h of historyV2) {
    for (const c of h?.components || []) {
      if (!sparkMap[c.id]) sparkMap[c.id] = [];
      if (typeof c.health === 'number' && Number.isFinite(c.health)) {
        sparkMap[c.id].push(c.health);
      }
    }
  }

  const orderIndex = Object.fromEntries(COMPONENT_ORDER_V2.map((id, idx) => [id, idx]));
  const enriched = rawList.map((c) => {
    const meta = COMPONENT_META_V2[c.id] || { id: c.id, label: c.name || c.id };
    const healthFrac = typeof c.health === 'number'
      ? (c.health > 1.0001 ? +(c.health / 100).toFixed(3) : c.health)
      : null;
    const chip = componentStateChip(c);
    const derivedStatus = chip.key === 'alert'
      ? (typeof c.index === 'number' && c.index >= 0.70 ? 'critical' : 'warning')
      : (chip.key === 'secondary'
        ? 'secondary'
        : (chip.key === 'sensor_suspect' || chip.key === 'no_data' ? 'warning' : 'normal'));
    return {
      ...c,
      role: c.role || (chip.key === 'alert' ? 'primary' : (chip.key === 'secondary' ? 'secondary' : 'healthy')),
      name: meta.label,
      healthFrac,
      status: c.status || derivedStatus,
      chip,
      sparkline: (sparkMap[c.id] || []).slice(-24),
    };
  });

  // Sort by role (primary -> secondary -> healthy), then alert, index, z descending.
  enriched.sort((a, b) => {
    const aRole = ROLE_ORDER[a.role] ?? (a.alert ? 0 : 2);
    const bRole = ROLE_ORDER[b.role] ?? (b.alert ? 0 : 2);
    if (aRole !== bRole) return aRole - bRole;
    const aAlert = a.alert ? 1 : 0;
    const bAlert = b.alert ? 1 : 0;
    if (bAlert !== aAlert) return bAlert - aAlert;
    const idxDiff = (b.index ?? 0) - (a.index ?? 0);
    if (Math.abs(idxDiff) > 1e-4) return idxDiff;
    const zDiff = (b.z ?? 0) - (a.z ?? 0);
    if (Math.abs(zDiff) > 1e-3) return zDiff;
    return (orderIndex[a.id] ?? 99) - (orderIndex[b.id] ?? 99);
  });

  return enriched;
}

export function normalizeSignalsV2(stateV2) {
  const list = Array.isArray(stateV2?.signals) ? stateV2.signals : [];
  if (!list.length) return [];
  const byId = Object.fromEntries(list.map((s) => [s.id, s]));
  const ordered = SIGNAL_META_V2.filter((m) => byId[m.id]).map((m) => ({
    ...byId[m.id],
    label: m.label,
    unit: m.unit,
    v1Key: m.v1Key,
  }));
  for (const s of list) {
    if (!SIGNAL_META_BY_ID[s.id]) {
      ordered.push({ ...s, label: s.id, unit: '', v1Key: s.id });
    }
  }
  return ordered;
}

/** Build a clean v1-compatible UI projection directly from a v2 state frame (zero fake numeric defaults). */
export function stateV1FromV2(v2, healthMeta = null) {
  if (!v2) return null;
  const sigById = Object.fromEntries((v2.signals || []).map((s) => [s.id, s]));
  const telemetry = {};
  const expected = {};
  const quality = {};
  const expected_extra = {};
  const quality_extra = {};

  for (const m of SIGNAL_META_V2) {
    const s = sigById[m.id];
    if (!s) continue;
    if (m.id === 'rpm') {
      telemetry.speed_rpm = s.measured;
    } else if (m.id === 'motor_temp' || m.id === 'seal_leakage') {
      telemetry[m.v1Key] = s.measured;
      if (s.expected != null) expected_extra[m.v1Key] = s.expected;
      quality_extra[m.v1Key] = s.quality === 'missing' ? 'missing' : (s.quality === 'out_of_range' ? 'missing' : s.quality);
    } else {
      telemetry[m.v1Key] = s.measured;
      if (s.expected != null) expected[m.v1Key] = s.expected;
      quality[m.v1Key] = s.quality === 'missing' || s.quality === 'out_of_range' ? 'dropout' : s.quality;
    }
  }
  const ctx = v2.context || {};
  telemetry.load_pct = ctx.load != null ? +(Number(ctx.load) * 100).toFixed(1) : null;
  telemetry.ambient_temp_c = ctx.ambient != null ? +Number(ctx.ambient).toFixed(1) : null;

  const comps = v2.components || [];
  const healths = comps.map((c) => (typeof c.health === 'number' ? Math.min(1, Math.max(0, c.health / 100)) : null)).filter((v) => v !== null);
  const zs = comps.map((c) => c.z).filter((v) => typeof v === 'number' && Number.isFinite(v));
  const indices = comps.map((c) => c.index).filter((v) => typeof v === 'number' && Number.isFinite(v));

  const health_score = healths.length ? +Math.min(...healths).toFixed(3) : null;
  const maxIndex = indices.length ? Math.min(1, Math.max(...indices)) : null;
  const anomaly_score = zs.length ? +Math.min(1, Math.max(...zs) / 10).toFixed(3) : null;
  const r24 = v2.risk_24h || {};
  const risk = r24.p != null ? r24.p : maxIndex;

  const top1 = v2.diagnosis?.top3?.[0] || null;
  const isSensor = v2.diagnosis?.verdict === 'sensor';
  const diagnosis = v2.diagnosis
    ? {
        component: isSensor ? null : (top1?.component || null),
        failure_mode: isSensor ? 'sensor_fault' : (top1?.mode || 'degradation'),
        label: isSensor ? 'Sensor fault detected' : (top1?.mode ? top1.mode.replace(/_/g, ' ') : 'Asset fault'),
        confidence: top1?.probability ?? null,
        sensor_fault: isSensor,
        evidence: v2.diagnosis.reasons || [],
        causal_chain: v2.diagnosis.causal_path || [],
        primary_components: v2.diagnosis.primary_components || [],
        secondary_components: v2.diagnosis.secondary_components || [],
        primary_faults: v2.diagnosis.primary_faults || [],
      }
    : null;

  const sortedComps = normalizeComponentsV2(v2);
  const compById = Object.fromEntries(sortedComps.map((c) => [c.id, c]));
  const targetComp = (top1?.component && comps.find((c) => c.id === top1.component)) || sortedComps[0] || comps[0];
  const rulObj = targetComp?.rul || { p10: null, p50: null, p90: null, reason: 'no_trend' };

  const statusNorm = v2.status === 'alert' ? (maxIndex != null && maxIndex >= 0.7 ? 'critical' : 'warning') : v2.status;
  const engineMode = healthMeta?.engine_mode ?? healthMeta?.mode ?? null;
  const forecasterLoaded = healthMeta?.forecaster_loaded ?? r24.calibrated;
  const isFallback = Boolean(healthMeta?.is_fallback || (engineMode && engineMode !== 'twinforge') || healthMeta?.status === 'degraded');

  const alerts = [];
  if (diagnosis) {
    if (diagnosis.sensor_fault) {
      alerts.push({
        id: `${diagnosis.failure_mode}-${v2.tick}`,
        level: 'warning',
        role: 'sensor',
        component: null,
        message: `Sensor fault: ${(v2.diagnosis.faulty_sensors || []).join(', ') || 'channel quality degraded'}`,
        ts: Date.now(),
      });
    } else {
      const pFaults = Array.isArray(diagnosis.primary_faults) && diagnosis.primary_faults.length
        ? diagnosis.primary_faults
        : [{ mode: diagnosis.failure_mode, component: diagnosis.component }];
      for (const pf of pFaults) {
        const pMode = String(pf.mode || diagnosis.failure_mode || 'fault').replace(/_/g, ' ');
        const pComp = pf.component || diagnosis.component || 'pump';
        alerts.push({
          id: `primary-${pMode}-${pComp}`,
          level: statusNorm === 'critical' ? 'critical' : 'warning',
          role: 'primary',
          component: pComp,
          message: `${pMode} in ${String(pComp).replace(/_/g, ' ')}`,
          ts: Date.now(),
        });
      }
      for (const secId of diagnosis.secondary_components || []) {
        const secComp = compById[secId];
        const secLabel = COMPONENT_META_V2[secId]?.label || secId;
        const secReason = secComp?.role_reason || 'Possibly affected (shared signals / dependency)';
        alerts.push({
          id: `secondary-${secId}`,
          level: 'muted',
          role: 'secondary',
          component: secId,
          message: `${secLabel} — ${secReason}`,
          ts: Date.now(),
        });
      }
    }
  }

  return {
    tick: v2.tick,
    scenario: v2.scenario,
    status: statusNorm,
    status_reason: v2.status_reason,
    pump_state: v2.pump_state,
    trip: v2.trip,
    twin_clock: v2.twin_time?.iso || '',
    twin_time: v2.twin_time,
    speed: v2.speed,
    playing: v2.playing,
    cycle_ms: v2.cycle_ms,
    health_score,
    health_index: health_score,
    anomaly_score,
    risk,
    risk_24h: r24.calibrated ? r24.p : null,
    forecaster_loaded: forecasterLoaded,
    is_fallback: isFallback,
    engine_mode: engineMode,
    model_versions: healthMeta?.model_versions || {},
    rul_hours: { p10: rulObj.p10, p50: rulObj.p50, p90: rulObj.p90 },
    rul_reason: rulObj.reason || 'no_trend',
    telemetry,
    expected,
    quality,
    expected_extra,
    quality_extra,
    components: sortedComps.map((c) => ({
      id: c.id,
      name: c.name,
      health: c.healthFrac ?? 0,
      status: c.status,
      risk: c.index,
      alert: c.alert,
      role: c.role || 'healthy',
      role_reason: c.role_reason || null,
      data_quality: c.data_quality,
      rul: c.rul,
      z: c.z,
    })),
    diagnosis,
    alerts,
  };
}
