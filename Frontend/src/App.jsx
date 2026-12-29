import { useCallback, useEffect, useState } from 'react';
import { Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import Header from './components/Header.jsx';
import Footer from './components/Footer.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import EngineModeBanner from './components/EngineModeBanner.jsx';
import JudgeConsole from './components/JudgeConsole.jsx';
import GuidedTour, { TOUR_STEPS } from './components/GuidedTour.jsx';
import Dashboard from './pages/Dashboard.jsx';
import WhatIf from './pages/WhatIf.jsx';
import Evaluation from './pages/Evaluation.jsx';
import Replay from './pages/Replay.jsx';
import NotFound from './pages/NotFound.jsx';
import { TwinProvider, useTwin } from './TwinContext.jsx';
import { api } from './api.js';

function isEditableTarget(el) {
  if (!el || typeof el.tagName !== 'string') return false;
  const tag = el.tagName.toUpperCase();
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
  return Boolean(el.isContentEditable);
}

function AppShell() {
  const { state, healthMeta: ctxHealth } = useTwin();
  const navigate = useNavigate();
  const location = useLocation();
  const [localHealth, setLocalHealth] = useState(null);
  const [judgeOpen, setJudgeOpen] = useState(false);
  const [tourActive, setTourActive] = useState(false);
  const [tourStep, setTourStep] = useState(0);
  const [presentationMode, setPresentationMode] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle('presentation-mode', presentationMode);
    return () => {
      document.documentElement.classList.remove('presentation-mode');
    };
  }, [presentationMode]);

  useEffect(() => {
    if (ctxHealth) return undefined;
    let alive = true;
    if (typeof api.health === 'function') {
      api.health()
        .then((h) => {
          if (alive && h) setLocalHealth(h);
        })
        .catch(() => {});
    }
    return () => {
      alive = false;
    };
  }, [ctxHealth]);

  const startTour = useCallback(() => {
    setTourStep(0);
    setTourActive(true);
  }, []);

  const togglePresentation = useCallback(() => {
    setPresentationMode((v) => !v);
  }, []);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (isEditableTarget(e.target)) return;

      const key = e.key;
      if (key === 'j' || key === 'J') {
        e.preventDefault();
        setJudgeOpen((v) => !v);
        return;
      }
      if (key === 'p' || key === 'P') {
        e.preventDefault();
        setPresentationMode((v) => !v);
        return;
      }
      if (key === 't' || key === 'T') {
        e.preventDefault();
        setTourActive((prev) => {
          if (!prev) setTourStep(0);
          return !prev;
        });
        return;
      }
      if (key === '?') {
        e.preventDefault();
        setShortcutsOpen((v) => !v);
        return;
      }
      if (key === 'Escape' && shortcutsOpen) {
        setShortcutsOpen(false);
        return;
      }
      if (key === ']' && tourActive) {
        e.preventDefault();
        setTourStep((s) => Math.min(TOUR_STEPS.length - 1, s + 1));
        return;
      }
      if (key === '[' && tourActive) {
        e.preventDefault();
        setTourStep((s) => Math.max(0, s - 1));
        return;
      }
      if (key === '1') navigate('/');
      else if (key === '2') navigate('/whatif');
      else if (key === '3') navigate('/evaluation');
      else if (key === '4') navigate('/replay');
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [navigate, tourActive, shortcutsOpen]);

  const healthMeta = ctxHealth || localHealth;
  const engineMode = state?.engine_mode ?? healthMeta?.engine_mode ?? healthMeta?.mode ?? null;
  const isFallback = state
    ? Boolean(state.is_fallback || engineMode === 'simulated' || engineMode === 'fallback')
    : Boolean(healthMeta?.is_fallback || (engineMode && engineMode !== 'twinforge'));
  const forecasterLoaded = healthMeta?.forecaster_loaded ?? state?.forecaster_loaded ?? null;

  return (
    <div className="app">
      <Header
        presentationMode={presentationMode}
        onTogglePresentation={togglePresentation}
        onStartTour={startTour}
        tourActive={tourActive}
      />
      {location.pathname !== '/' && (
        <EngineModeBanner
          engineMode={engineMode}
          isFallback={isFallback}
          forecasterLoaded={forecasterLoaded}
          healthStatus={healthMeta?.status ?? null}
          degradedReasons={healthMeta?.degraded_reasons}
        />
      )}
      <GuidedTour
        active={tourActive}
        stepIndex={tourStep}
        onStepChange={setTourStep}
        onClose={() => setTourActive(false)}
      />
      <JudgeConsole
        open={judgeOpen}
        onClose={() => setJudgeOpen(false)}
        currentScenario={state?.scenario}
        playing={state?.playing}
        speed={state?.speed}
        presentationMode={presentationMode}
        tourActive={tourActive}
        onTogglePresentation={togglePresentation}
        onStartTour={startTour}
      />
      {shortcutsOpen && (
        <aside className="shortcuts-popover card" role="dialog" aria-label="Keyboard shortcuts" data-testid="shortcuts-help">
          <h2>
            <span>Keyboard Shortcuts</span>
            <button type="button" className="btn" onClick={() => setShortcutsOpen(false)}>Close ✕</button>
          </h2>
          <ul className="shortcuts-list">
            <li><kbd>J</kbd><span>Toggle Judge Console drawer (requires judge token)</span></li>
            <li><kbd>T</kbd><span>Toggle 3-minute Guided Tour</span></li>
            <li><kbd>P</kbd><span>Toggle Presentation Mode (large type, hides dev controls)</span></li>
            <li><kbd>[</kbd> / <kbd>]</kbd><span>Previous / Next tour step</span></li>
            <li><kbd>1</kbd>–<kbd>4</kbd><span>Dashboard / What-If / Evaluation / Replay (no reload)</span></li>
          </ul>
        </aside>
      )}
      <ErrorBoundary>
        <Routes>
          <Route path="/" element={<Dashboard presentationMode={presentationMode} />} />
          <Route path="/whatif" element={<WhatIf />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/replay" element={<Replay />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </ErrorBoundary>
      <Footer />
    </div>
  );
}

export default function App() {
  return (
    <TwinProvider>
      <AppShell />
    </TwinProvider>
  );
}
