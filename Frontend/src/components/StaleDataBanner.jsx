export default function StaleDataBanner({ stale, ageMs }) {
  if (!stale) return null;
  return (
    <div className="banner stale" role="alert">
      Data is stale: no update for {Math.round((ageMs || 0) / 1000)} s. Showing last known state.
    </div>
  );
}
