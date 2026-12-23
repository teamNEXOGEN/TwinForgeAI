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
    expect(screen.getByTestId('model-versions-badge')).toHaveTextContent('RidgeCV@2026-12-21');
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
});
