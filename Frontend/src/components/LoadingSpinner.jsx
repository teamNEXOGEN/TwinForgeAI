export default function LoadingSpinner({ label = 'Loading…' }) {
  return (
    <div className="center muted" role="status">
      <div className="spinner" />
      {label}
    </div>
  );
}
