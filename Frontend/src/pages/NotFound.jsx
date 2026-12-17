import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <main className="page">
      <div className="card center">
        <h1>404 · Page not found</h1>
        <p className="muted">That TwinForgeAI view does not exist.</p>
        <Link className="btn primary" to="/">Back to pump dashboard</Link>
      </div>
    </main>
  );
}
