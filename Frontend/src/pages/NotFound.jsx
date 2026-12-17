import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <main className="page"><div className="card center"><h2 style={{ justifyContent: 'center' }}>404: page not found</h2><Link to="/">Back to dashboard</Link></div></main>
  );
}
