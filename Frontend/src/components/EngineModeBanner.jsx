export default function EngineModeBanner({
  engineMode = null,
  isFallback = false,
  forecasterLoaded = null,
  healthStatus = null,
  degradedReasons = [],
}) {
  const isDegraded = healthStatus === 'degraded';
  const inFallback = Boolean(
    isFallback
    || isDegraded
    || engineMode === 'simulated'
    || engineMode === 'fallback'
    || (engineMode && forecasterLoaded === false),
  );
  if (!inFallback) return null;

  const isSimulated = engineMode === 'simulated';
  const reasonNote = Array.isArray(degradedReasons) && degradedReasons.length > 0
    ? ` (${degradedReasons.join('; ')})`
    : '';
  return (
    <div className="banner fallback" role="alert" data-testid="fallback-engine-banner">
      <span className="banner-inner">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
          <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
          <line x1="12" y1="9" x2="12" y2="13" />
          <line x1="12" y1="17" x2="12.01" y2="17" />
        </svg>
        <span>
          {isSimulated
            ? 'Fallback alert: Running in Simulated Engine mode (AI/ML pipeline inactive; forecaster not loaded).'
            : isDegraded
              ? `Degraded engine alert: Running with degraded AI/ML model status${reasonNote}.`
              : 'Fallback alert: AI/ML engine running in degraded fallback mode (CQR forecaster not loaded).'}
        </span>
      </span>
    </div>
  );
}
