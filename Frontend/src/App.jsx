import { Route, Routes } from 'react-router-dom';
import Header from './components/Header.jsx';
import Footer from './components/Footer.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import Dashboard from './pages/Dashboard.jsx';
import WhatIf from './pages/WhatIf.jsx';
import Evaluation from './pages/Evaluation.jsx';
import Replay from './pages/Replay.jsx';
import NotFound from './pages/NotFound.jsx';
import { TwinProvider } from './TwinContext.jsx';

export default function App() {
  return (
    <TwinProvider>
      <div className="app">
        <Header />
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
    </TwinProvider>
  );
}
