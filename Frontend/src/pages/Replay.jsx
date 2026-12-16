import { useTwin } from '../TwinContext.jsx';
import ReplayControls from '../components/ReplayControls.jsx';
import ScenarioInjector from '../components/ScenarioInjector.jsx';
import ReplayTimeline from '../components/ReplayTimeline.jsx';
import EventLog from '../components/EventLog.jsx';

export default function Replay() {
  const { state, history } = useTwin();
  return (
    <main className="page">
      <ReplayTimeline history={history} />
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
