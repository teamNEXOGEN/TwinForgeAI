/**
 * Domain calculations and subsystem specs for an industrial centrifugal water pump
 * (TwinForgeAI PS GITACVPS002). Derived strictly from live telemetry & baseline expectations.
 */

export const PUMP_SUBSYSTEMS = {
  motor: {
    name: 'Drive Motor',
    role: 'Converts electrical power into shaft torque at ~2900 RPM nominal speed.',
    signals: ['Motor current (A)', 'Speed (RPM)'],
    faultMode: 'Overheating / winding overload',
    checks: [
      'Inspect stator winding temperature and cooling fan airflow.',
      'Check phase current balance and supply voltage stability.',
      'Verify motor load vs nominal pump curve.',
    ],
  },
  bearings: {
    name: 'Shaft Bearings',
    role: 'Supports radial and axial impeller shaft loads with minimal friction.',
    signals: ['Vibration (mm/s)', 'Bearing temp (°C)'],
    faultMode: 'Bearing wear / lubrication breakdown',
    checks: [
      'Inspect bearing grease/oil level and check for metallic particulates.',
      'Verify shaft laser alignment and bearing housing vibration spectrum.',
      'Plan bearing replacement prior to seizing threshold.',
    ],
  },
  impeller: {
    name: 'Centrifugal Impeller',
    role: 'Transfers kinetic energy to water, converting velocity to discharge head.',
    signals: ['Suction pressure (bar)', 'Flow (m³/h)', 'Vibration (mm/s)'],
    faultMode: 'Cavitation / vane erosion',
    checks: [
      'Check suction strainer and upstream isolation valve for restriction.',
      'Verify Net Positive Suction Head (NPSH) margin above vapor pressure.',
      'Inspect impeller leading edges for cavitation pitting.',
    ],
  },
  seal: {
    name: 'Mechanical Seal',
    role: 'Prevents pressurized pumped water leakage along the rotating shaft.',
    signals: ['Discharge pressure (bar)', 'Flow (m³/h)'],
    faultMode: 'Seal face wear / internal recirculation leak',
    checks: [
      'Inspect seal flush line pressure and visible gland weepage.',
      'Check seal faces and O-rings for thermal cracking or scoring.',
      'Verify axial shaft runout stays within seal tolerance.',
    ],
  },
  casing: {
    name: 'Volute Casing',
    role: 'Collects impeller discharge and diffuses velocity into static pressure head.',
    signals: ['Discharge pressure (bar)', 'Flow (m³/h)'],
    faultMode: 'Wear-ring clearance / casing erosion',
    checks: [
      'Measure discharge nozzle pressure drop against baseline pump curve.',
      'Inspect wear-ring clearance during next scheduled teardown.',
      'Check flange gaskets and anchor bolts for structural looseness.',
    ],
  },
};

export function computePumpHydraulics(telemetry = {}, expected = {}) {
  const suction = Number(telemetry.suction_pressure_bar);
  const discharge = Number(telemetry.discharge_pressure_bar);
  const flow = Number(telemetry.flow_m3h);
  const expSuction = Number(expected.suction_pressure_bar);
  const expDischarge = Number(expected.discharge_pressure_bar);
  const expFlow = Number(expected.flow_m3h);

  const hasPressure = Number.isFinite(suction) && Number.isFinite(discharge);
  const deltaP = hasPressure ? +(discharge - suction).toFixed(2) : null;
  const headMeters = deltaP !== null ? +(deltaP * 10.197).toFixed(1) : null;
  const expDeltaP =
    Number.isFinite(expSuction) && Number.isFinite(expDischarge)
      ? +(expDischarge - expSuction).toFixed(2)
      : null;

  const hydraulicPowerKw =
    deltaP !== null && Number.isFinite(flow)
      ? +(((flow / 3600) * deltaP) * 100).toFixed(2)
      : null;

  const flowDeviationPct =
    Number.isFinite(flow) && Number.isFinite(expFlow) && Math.abs(expFlow) > 1e-6
      ? +(((flow - expFlow) / expFlow) * 100).toFixed(1)
      : null;

  let npshStatus = 'Nominal NPSH';
  let npshTone = 'normal';
  if (Number.isFinite(suction)) {
    if (suction < 1.1) {
      npshStatus = 'Cavitation Risk';
      npshTone = 'critical';
    } else if (suction < 1.45) {
      npshStatus = 'Low Suction Margin';
      npshTone = 'warning';
    }
  }

  return {
    deltaP,
    expDeltaP,
    headMeters,
    hydraulicPowerKw,
    flowDeviationPct,
    npshStatus,
    npshTone,
  };
}

export function signalResidual(telemetry = {}, expected = {}, key) {
  const actual = telemetry?.[key];
  const exp = expected?.[key];
  if (actual === undefined || actual === null || exp === undefined || exp === null) {
    return { actual: null, expected: null, delta: null, pct: null };
  }
  const delta = +(actual - exp).toFixed(3);
  const pct = Math.abs(exp) > 1e-6 ? +(((actual - exp) / exp) * 100).toFixed(1) : null;
  return { actual, expected: exp, delta, pct };
}
