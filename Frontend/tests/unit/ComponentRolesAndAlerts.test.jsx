import { render, screen } from '@testing-library/react';
import ComponentTiles from '../../src/components/ComponentTiles.jsx';
import AnomalyAlerts from '../../src/components/AnomalyAlerts.jsx';
import DiagnosisPanel from '../../src/components/DiagnosisPanel.jsx';
import { COMPONENT_ORDER_V2, SIGNAL_META_V2, normalizeComponentsV2, stateV1FromV2 } from '../../src/utils/v2Adapter.js';

function makeRoleStateV2({ primaryComps, secondaryComps, primaryFaults }) {
  const components = COMPONENT_ORDER_V2.map((id) => {
    const isPrim = primaryComps.includes(id);
    const isSec = secondaryComps.includes(id);
    return {
      id,
      health: isPrim ? 58 : isSec ? 62 : 98,
      index: isPrim ? 0.52 : isSec ? 0.45 : 0.02,
      z: isPrim ? 12.0 : isSec ? 8.5 : 0.3,
      alert: isPrim || isSec,
      role: isPrim ? 'primary' : isSec ? 'secondary' : 'healthy',
      role_reason: isPrim
        ? `Primary fault source (${id})`
        : isSec
          ? `Possibly affected: shares vibration with '${primaryComps[0]}'`
          : null,
      data_quality: 'ok',
      rul: isPrim ? { p10: 14, p50: 20, p90: 28, reason: 'degrading' } : { p10: null, p50: null, p90: null, reason: 'healthy' },
    };
  });

  const signals = SIGNAL_META_V2.map((s) => ({
    id: s.id,
    measured: 10,
    expected: 8,
    residual: 2,
    z: s.id === 'vibration' ? 12.0 : 0.2,
    quality: 'ok',
  }));

  return {
    tick: 50,
    scenario: primaryFaults.length > 1 ? 'multi_fault' : 'bearing_wear',
    status: 'warning',
    status_reason: primaryFaults[0]?.mode || 'bearing_wear',
    pump_state: 'running',
    trip: null,
    twin_time: { iso: '2027-01-02T10:00:00Z', hours: 25 },
    speed: 1,
    playing: true,
    cycle_ms: 9.0,
    context: { load: 0.8, ambient: 28 },
    components,
    signals,
    diagnosis: {
      top3: primaryFaults,
      verdict: 'asset',
      causal_path: [primaryComps[0]],
      primary_components: primaryComps,
      secondary_components: secondaryComps,
      primary_faults: primaryFaults,
      faulty_sensors: [],
      reasons: ['Vibration +12σ above envelope'],
    },
    risk_24h: { p: 0.35, lo: 0.2, hi: 0.5, calibrated: true },
  };
}

describe('Primary / Secondary (Possibly Affected) / Healthy UI rendering', () => {
  it('shows 1 primary alert and muted "possibly affected" badges and alerts for bearing_wear', () => {
    const v2 = makeRoleStateV2({
      primaryComps: ['bearing'],
      secondaryComps: ['coupling', 'shaft', 'impeller'],
      primaryFaults: [{ mode: 'bearing_wear', component: 'bearing', probability: 0.96 }],
    });
    const comps = normalizeComponentsV2(v2, []);
    const v1 = stateV1FromV2(v2, { engine_mode: 'twinforge', forecaster_loaded: true });

    render(
      <>
        <ComponentTiles components={comps} selectedId="bearing" onSelect={() => {}} />
        <AnomalyAlerts alerts={v1.alerts} />
        <DiagnosisPanel diagnosis={v1.diagnosis} diagnosisV2={v2.diagnosis} selectedId="bearing" />
      </>,
    );

    expect(screen.getByTestId('chip-bearing')).toHaveTextContent('alert');
    for (const sec of ['coupling', 'shaft', 'impeller']) {
      expect(screen.getByTestId(`chip-${sec}`)).toHaveTextContent('possibly affected');
      expect(screen.getByTestId(`tile-${sec}`)).toHaveClass('secondary');
    }
    expect(screen.getByTestId('chip-motor')).toHaveTextContent('normal');
    expect(screen.getByTestId('asset-fault-alerts').querySelectorAll('.alert')).toHaveLength(1);
    expect(screen.getByTestId('secondary-affected-alerts')).toHaveTextContent('Possibly Affected');
    expect(screen.getByTestId('secondary-affected-alerts').querySelectorAll('.alert.muted')).toHaveLength(3);
  });

  it('keeps two primary alerts when concurrent multi_fault is active', () => {
    const v2 = makeRoleStateV2({
      primaryComps: ['bearing', 'motor'],
      secondaryComps: ['coupling', 'shaft', 'impeller'],
      primaryFaults: [
        { mode: 'bearing_wear', component: 'bearing', probability: 0.95 },
        { mode: 'overheating', component: 'motor', probability: 0.92 },
      ],
    });
    const comps = normalizeComponentsV2(v2, []);
    const v1 = stateV1FromV2(v2, { engine_mode: 'twinforge', forecaster_loaded: true });

    render(
      <>
        <ComponentTiles components={comps} selectedId="bearing" onSelect={() => {}} />
        <AnomalyAlerts alerts={v1.alerts} />
        <DiagnosisPanel diagnosis={v1.diagnosis} diagnosisV2={v2.diagnosis} selectedId="bearing" />
      </>,
    );

    expect(screen.getByTestId('chip-bearing')).toHaveTextContent('alert');
    expect(screen.getByTestId('chip-motor')).toHaveTextContent('alert');
    expect(screen.getByTestId('chip-coupling')).toHaveTextContent('possibly affected');
    expect(screen.getByTestId('asset-fault-alerts').querySelectorAll('.alert')).toHaveLength(2);
    expect(screen.getByTestId('diagnosis-panel')).toHaveTextContent('Primary components (2)');
  });
});
