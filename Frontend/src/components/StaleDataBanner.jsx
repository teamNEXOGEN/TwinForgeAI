export default function StaleDataBanner({ stale, ageMs }) {
  if (!stale) return null;
  const ageText = ageMs !== null && ageMs !== undefined ? `no update for ${Math.round(ageMs / 1000)} s. ` : '';
  return (
    <div className="banner stale" role="alert" data-testid="stale-data-banner">
      <span className="banner-inner">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        <span>Data is stale: {ageText}Showing last known state.</span>
      </span>
    </div>
  );
}
