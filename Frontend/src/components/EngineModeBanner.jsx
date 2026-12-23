export default function EngineModeBanner({ engineMode = null, isFallback = false, forecasterLoaded = null }) {
  const inFallback = Boolean(
    isFallback
    || engineMode === 'simulated'
    || engineMode === 'fallback'
    || (engineMode && forecasterLoaded === false),
  );
  if (!inFallback) return null;

  const isSimulated = engineMode === 'simulated';
  return (
    <div className="banner fallback" role="alert" data-testid="fallback-engine-banner">
      {isSimulated
        ? 'Fallback alert: Running in Simulated Engine mode (AI/ML pipeline inactive; forecaster not loaded).'
        : 'Fallback alert: AI/ML engine running in degraded fallback mode (CQR forecaster not loaded).'}
    </div>
  );
}
