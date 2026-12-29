import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { Header } from '../../src/components/Header.jsx';
import EngineModeBanner from '../../src/components/EngineModeBanner.jsx';
import { useTwin } from '../../src/TwinContext.jsx';

vi.mock('../../src/TwinContext.jsx', () => ({ useTwin: vi.fn() }));

const healthyAiMlState = {
  tick: 12,
  status: 'normal',
  scenario: 'normal_operation',
  pump_state: 'running',
  speed: 2,
  playing: true,
  twin_clock: '2027-01-01T00:12:00+00:00',
  engine_mode: 'twinforge',
  is_fallback: false,
  forecaster_loaded: true,
  model_versions: {
    baseline: 'RidgeCV@2026-12-21',
    classifier: 'HistGB-9m@2026-12-21',
    forecaster: 'CQR-P25-isotonic@2026-12-21',
  },
  quality: { vibration_mm_s: 'ok' },
  cycle_ms: 8.4,
};

describe('Engine & Model Header Badge + Fallback Red Banner + Stale Guard', () => {
  it('displays engine mode, model versions, forecaster loaded, twin clock, and speed', () => {
    useTwin.mockReturnValue({ state: healthyAiMlState, wsStatus: 'open', stale: false, ageMs: 200 });
    render(
      <MemoryRouter>
        <Header />
        <EngineModeBanner
          engineMode={healthyAiMlState.engine_mode}
          isFallback={healthyAiMlState.is_fallback}
          forecasterLoaded={healthyAiMlState.forecaster_loaded}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId('engine-mode-badge')).toHaveTextContent('AI/ML Engine');
    expect(screen.getByTestId('models-loaded-badge').getAttribute('title')).toContain('RidgeCV@2026-12-21');
    expect(screen.getByTestId('forecaster-loaded-badge')).toHaveTextContent('forecaster loaded');
    expect(screen.getByTestId('twin-clock-badge')).toHaveTextContent('Twin 2027-01-01 00:12:00 UTC · 2×');
    expect(screen.getByTestId('ws-pill')).toHaveTextContent('Live');
    expect(screen.queryByTestId('fallback-engine-banner')).not.toBeInTheDocument();
  });

  it('shows red banner and fallback status within one tick when switching to fallback or simulated mode', () => {
    useTwin.mockReturnValue({ state: healthyAiMlState, wsStatus: 'open', stale: false });
    const { rerender } = render(
      <MemoryRouter>
        <Header />
        <EngineModeBanner
          engineMode={healthyAiMlState.engine_mode}
          isFallback={healthyAiMlState.is_fallback}
          forecasterLoaded={healthyAiMlState.forecaster_loaded}
        />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId('fallback-engine-banner')).not.toBeInTheDocument();

    const nextTickSimulated = {
      ...healthyAiMlState,
      tick: 13,
      engine_mode: 'simulated',
      is_fallback: true,
      forecaster_loaded: false,
      model_versions: { baseline: 'physics-sim', classifier: 'signature-rule', forecaster: 'theilsen-sim' },
    };
    useTwin.mockReturnValue({ state: nextTickSimulated, wsStatus: 'open', stale: false });
    rerender(
      <MemoryRouter>
        <Header />
        <EngineModeBanner
          engineMode={nextTickSimulated.engine_mode}
          isFallback={nextTickSimulated.is_fallback}
          forecasterLoaded={nextTickSimulated.forecaster_loaded}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId('engine-mode-badge')).toHaveTextContent('Simulated Engine');
    expect(screen.getByTestId('forecaster-loaded-badge')).toHaveTextContent('forecaster fallback');
    const banner = screen.getByTestId('fallback-engine-banner');
    expect(banner).toHaveClass('banner', 'fallback');
    expect(banner).toHaveTextContent(/Simulated Engine/i);
  });

  it('never shows Live in the header when telemetry is stale', () => {
    useTwin.mockReturnValue({ state: healthyAiMlState, wsStatus: 'open', stale: true, ageMs: 8200 });
    render(
      <MemoryRouter>
        <Header />
      </MemoryRouter>,
    );

    const pill = screen.getByTestId('ws-pill');
    expect(pill).toHaveTextContent('Stale');
    expect(pill).not.toHaveTextContent(/Live/i);
    expect(screen.queryByText(/^Live$/i)).not.toBeInTheDocument();
  });

  it('shows Reconnecting link state, models loaded n/n with sha256 hover tooltip, >=14px bar, and degraded red banner', () => {
    const healthDegraded = {
      status: 'degraded',
      models: [
        { name: 'baseline_ridge', loaded: true, version: 'RidgeCV@2026-12-21', sha256: 'abc123def4567890' },
        { name: 'fault_classifier', loaded: true, version: 'HistGB-9m@2026-12-21', sha256: '1112223334445556' },
        { name: 'rul_forecaster', loaded: false, version: null, sha256: null },
      ],
      degraded_reasons: ['rul_forecaster missing'],
    };
    useTwin.mockReturnValue({ state: { ...healthyAiMlState, forecaster_loaded: false }, healthMeta: healthDegraded, wsStatus: 'connecting', stale: false });
    render(
      <MemoryRouter>
        <Header />
        <EngineModeBanner
          engineMode="twinforge"
          isFallback={false}
          forecasterLoaded={false}
          healthStatus={healthDegraded.status}
          degradedReasons={healthDegraded.degraded_reasons}
        />
      </MemoryRouter>,
    );

    const bar = screen.getByTestId('header-status-bar');
    expect(bar).toHaveStyle({ fontSize: '14px' });
    const modelsBadge = screen.getByTestId('models-loaded-badge');
    expect(modelsBadge).toHaveTextContent('Models loaded: 2/3');
    expect(modelsBadge.getAttribute('title')).toContain('sha256:abc123def456');
    expect(screen.getByTestId('ws-pill')).toHaveTextContent('Reconnecting');
    expect(screen.getByTestId('fallback-engine-banner')).toHaveClass('banner', 'fallback');
  });

  it('shows Not calibrated, Calibrated, and Outside calibrated envelope badges in header', () => {
    useTwin.mockReturnValue({
      state: { ...healthyAiMlState, calibrated: false, outside_calibrated_envelope: false },
      wsStatus: 'open',
      stale: false,
    });
    const { rerender } = render(
      <MemoryRouter>
        <Header />
      </MemoryRouter>,
    );
    expect(screen.getByTestId('calibration-badge')).toHaveTextContent('Not calibrated');
    expect(screen.queryByTestId('outside-envelope-badge')).not.toBeInTheDocument();

    useTwin.mockReturnValue({
      state: {
        ...healthyAiMlState,
        calibrated: true,
        calibration: {
          calibrated: true,
          calibrated_at: '2027-01-01T00:12:00+00:00',
          sample_count: 1440,
          load_range: [45.0, 95.0],
          ambient_range: [20.0, 36.0],
        },
        outside_calibrated_envelope: true,
        envelope_warnings: ['load=112.0 outside calibrated range [45.0, 95.0]'],
      },
      wsStatus: 'open',
      stale: false,
    });
    rerender(
      <MemoryRouter>
        <Header />
      </MemoryRouter>,
    );
    expect(screen.getByTestId('calibration-badge')).toHaveTextContent('Calibrated');
    expect(screen.getByTestId('calibration-badge').getAttribute('title')).toContain('Samples: 1440');
    expect(screen.getByTestId('outside-envelope-badge')).toHaveTextContent('Outside calibrated envelope');
  });
});
