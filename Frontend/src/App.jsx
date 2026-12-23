import { useEffect, useState } from 'react';
import { Route, Routes } from 'react-router-dom';
import Header from './components/Header.jsx';
import Footer from './components/Footer.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import EngineModeBanner from './components/EngineModeBanner.jsx';
import Dashboard from './pages/Dashboard.jsx';
import WhatIf from './pages/WhatIf.jsx';
import Evaluation from './pages/Evaluation.jsx';
import Replay from './pages/Replay.jsx';
import NotFound from './pages/NotFound.jsx';
import { TwinProvider, useTwin } from './TwinContext.jsx';
import { api } from './api.js';

function AppShell() {
  const { state } = useTwin();
  const [healthMeta, setHealthMeta] = useState(null);

  useEffect(() => {
    let alive = true;
    if (typeof api.health === 'function') {
      api.health()
        .then((h) => {
          if (alive && h) setHealthMeta(h);
        })
        .catch(() => {});
    }
    return () => {
      alive = false;
    };
  }, []);

  const engineMode = state?.engine_mode ?? healthMeta?.engine_mode ?? healthMeta?.mode ?? null;
  const isFallback = state
    ? Boolean(state.is_fallback || engineMode === 'simulated' || engineMode === 'fallback')
    : Boolean(healthMeta?.is_fallback || (engineMode && engineMode !== 'twinforge'));
  const forecasterLoaded = state?.forecaster_loaded ?? healthMeta?.forecaster_loaded ?? null;

  return (
    <div className="app">
      <Header />
      <EngineModeBanner
        engineMode={engineMode}
        isFallback={isFallback}
        forecasterLoaded={forecasterLoaded}
      />
      <ErrorBoundary>
        <Routes>
          <Route path="/" element={<Dashboard />} />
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
