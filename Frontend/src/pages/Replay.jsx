import { useTwin } from '../TwinContext.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayTimeline from '../components/ReplayTimeline.jsx';
import EventLog from '../components/EventLog.jsx';
import HealthChart from '../components/HealthChart.jsx';

export default function Replay() {
  const { state, history } = useTwin();
  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Historical &amp; Controlled Replay</h1>
          <div className="page-sub">
            Reconstruct pump scenarios, inject controlled faults, step playback speed, and inspect exact warning timestamps
          </div>
        </div>
      </div>

      <ReplayTimeline history={history} />
      <HealthChart history={history} />
      <div className="grid cols-2">
        <div className="grid">
          <ReplayControls playing={state?.playing} speed={state?.speed} />
          <ScenarioInjector current={state?.scenario} />
        </div>
        <EventLog />
      </div>
    </main>
  );
}
