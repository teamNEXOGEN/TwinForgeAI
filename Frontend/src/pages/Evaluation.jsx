import { api } from '../api.js';
import { usePolling } from '../hooks/usePolling.js';
import MetricsPanel from '../components/MetricsPanel.jsx';
import TruthComparisonChart from '../components/TruthComparisonChart.jsx';
import LoadingSpinner from '../components/LoadingSpinner.jsx';

export default function Evaluation() {
  const { data, error } = usePolling(api.getMetrics, 10000);
  const { data: truth } = usePolling(api.getRulVsTruth, 3000);
  const { data: benchmarks } = usePolling(api.getBenchmarks, 30000);
  if (error && !data) return <main className="page"><div className="alert critical" role="alert">{error.message}</div></main>;
  if (!data) return <LoadingSpinner />;
  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Evaluation &amp; Ground-Truth Audit</h1>
          <div className="page-sub">
            Detection accuracy, RUL calibration error, warning lead time, held-out benchmarks, and strict truth isolation audit
          </div>
        </div>
      </div>

      <MetricsPanel metrics={data} benchmarks={benchmarks} />
      <TruthComparisonChart series={truth?.series} summary={truth?.summary} />
    </main>
  );
}
