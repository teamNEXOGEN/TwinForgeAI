# TwinForgeAI: UI Guide

Frontend for the centrifugal-water-pump digital twin (Team Nexogen, CHAKRAVYUH 2.0, PS GITACVPS002).
Stack: React 18 + Vite, React Router, Recharts. Tests: Vitest + Testing Library (unit), Playwright (e2e).

![Dashboard: bearing wear, critical](screenshots/03_dashboard_bearing_wear_critical.png)

## 1. Run it

```bash
cd frontend
npm install
npm run mock     # terminal 1: mock backend on :8000 (no real backend needed)
npm run dev      # terminal 2: http://localhost:5173
```

Vite proxies `/api` and `/ws` to `http://localhost:8000`, so the **same code** talks to the mock or to the real FastAPI backend. To use the real backend, stop the mock and start FastAPI on port 8000. To point elsewhere: `VITE_PROXY_TARGET=http://host:port npm run dev`.

| Command | What it does |
|---|---|
| `npm test` | Unit tests (Vitest) |
| `npm run e2e` | Playwright end-to-end specs (starts mock + dev server itself; first time: `npx playwright install chromium`) |
| `npm run lint` | ESLint |
| `npm run build` | Production build to `frontend/dist` (served by `nginx.conf`) |

## 2. Pages

| Route | Page | What a judge sees |
|---|---|---|
| `/` | Dashboard | Live health, anomaly score, risk, RUL band, component tiles, schematic, alerts, diagnosis, recommendation with Approve/Modify/Reject, scenario injector, causal fault trace |
| `/whatif` | What-If | Load / ambient / maintenance-delay levers, outcome vs baseline (RUL, risk, downtime, cost), 14-day risk projection, pin-and-compare of several scenarios |
| `/evaluation` | Evaluation | Performance metrics and predicted-RUL vs ground truth (evaluation only) |
| `/replay` | Replay | Play/pause/speed/reset, session timeline coloured by status, scenario injection, event log |

## 3. How the screen maps to the PS challenges

| Challenge | Where to look | Screenshot |
|---|---|---|
| **A1: Live monitoring.** High load is normal, not an alarm | Dashboard: telemetry chart shows *actual vs expected* (expected depends on load) | `01_dashboard_high_load_normal.png` |
| **A2: Degradation & prediction** | Warning -> Critical, rising risk, shrinking RUL band | `02_...warning.png`, `03_...critical.png` |
| Sensor fault vs pump fault | "Sensor fault (asset is not at fault)" in Diagnosis | `04_dashboard_sensor_fault.png` |
| Different failure mode | Cavitation points at the impeller | `05_dashboard_cavitation.png` |
| **A3: What-if & maintenance** | What-If page, pinned comparison | `06_whatif_scenario_compare.png` |
| Honest evaluation | Evaluation page, truth labelled "evaluation only" | `07_evaluation_rul_vs_truth.png` |
| Digital-twin replay | Replay page | `08_replay_timeline.png` |

## 4. Component map (`frontend/src`)

| Area | Components |
|---|---|
| State & data | `api.js`, `ws.js` (auto-reconnect), `TwinContext.jsx` (one shared socket), hooks `useTwinState`, `useRecommendation`, `useWhatIf`, `usePolling`, `useWebSocket` |
| Monitoring | `PumpSchematic`, `ComponentTiles`/`ComponentTile`, `TelemetryChart`, `SignalSelector`, `HealthChart`, `AnomalyAlerts`, `DiagnosisPanel`, `FailureModePanel`, `ComponentGraphView` |
| Prediction | `RiskRulChart`, `ConfidenceBand`, `TruthComparisonChart` |
| Decision | `RecommendationCard`, `ApprovalButtons` |
| What-if | `WhatIfPanel`, `WhatIfChart`, `ScenarioCompare` |
| Robustness | `SensorQualityBadge`, `StaleDataBanner`, `ErrorBoundary`, `LoadingSpinner` |
| Demo controls | `ReplayControls`, `ScenarioInjector`, `ReplayTimeline`, `EventLog`, `ExportReportButton` |

## 5. Robustness behaviour (built in, tested)

- **Socket drops:** reconnects with exponential backoff (1 s to 10 s) and falls back to polling `/api/state` every 2 s.
- **No data for 5 s** (`VITE_STALE_MS`): a "Data is stale" banner appears and clears when updates resume.
- **Sensor quality** (`ok` / `stuck` / `dropout` / `drift`): shown as a badge on the telemetry chart.
- **A paused twin sends no updates:** the controls apply the server's reply immediately, so Pause/Play never gets stuck.
- **A component crash** is caught by `ErrorBoundary` instead of blanking the page.

## 6. API the UI expects

Full contract, with request/response shapes: `PROJECT_NOTES.md`, Section 16. The Backend implementation in `docs/api_reference.md` is the source of truth; if a field name differs, the fix is in `frontend/src/api.js` and the component that reads it.

## 7. Suggested 3-minute UI demo

1. **Dashboard, normal.** Point at "expected vs actual": the baseline follows the load.
2. **Inject "High load (normal)".** Load jumps to about 90% and the twin stays Healthy with no alert. This is the point of load-aware detection.
3. **Inject "Bearing wear".** Watch the tile go amber then red, the schematic and causal trace light up, the RUL band shrink, and the recommendation change.
4. **Approve** the recommendation (human-in-the-loop). It is logged in the event log.
5. **Inject "Sensor stuck".** The UI says it's a sensor fault and the pump stays green.
6. **What-If.** +30% load and 7-day delay, pin it, compare with baseline.
7. **Evaluation.** Predicted RUL vs truth with MAE; "ground truth is never fed to the predictor".
8. **Export report** for the file you hand over.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| PowerShell: "running scripts is disabled" on `npm` | `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, or use `npm.cmd` |
| `npm run mock`: "Cannot find package 'ws'" | `mock/` must sit next to `frontend/`, and `npm install` must have run in `frontend/` |
| esbuild install-scripts warning | Ignore unless the build fails; then `npm install-scripts approve esbuild@0.21.5` |
| Header shows "connecting" / "closed" | Backend (or mock) is not on port 8000, or the WebSocket path is not `/ws/state` |
| "Data is stale" banner | The twin is paused or the backend stopped sending; press Play on the Replay page |
| Port 5173 / 8000 in use | An old server is still running: Ctrl+C in its terminal, or `netstat -ano \| findstr :8000` then `taskkill /PID <pid> /F` |
