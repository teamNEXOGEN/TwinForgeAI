# TwinForgeAI — Centrifugal Water Pump Digital Twin

TwinForgeAI is an AI/ML digital twin and failure-prediction system for an industrial centrifugal water pump (`centrifugal_pump_01` / `PUMP-CW-01`). It combines physics-conditioned Ridge baselines, multivariate Mahalanobis + EWMA/CUSUM anomaly detection, calibrated fault localization across 9 components and 9 signals, CQR + Kalman remaining-useful-life (RUL) uncertainty intervals, Monte-Carlo what-if simulation, and human-reviewed maintenance work orders.

---

## Quick Start (Docker — Recommended)

Starts the real AI/ML FastAPI backend (`twinforge-backend`) on `:8000` and the multi-stage Nginx-served React frontend (`twinforge-frontend`) on `:5173` (proxying `/api` and `/ws` to `twinforge-backend:8000`). No local `Frontend/dist` build or mock server is needed.

```bash
docker compose up --build
```

Open **http://localhost:5173**.

Verify the running stack with the smoke script:

```bash
python3 scripts/smoke_docker.py --base-url http://localhost:5173
```

### Operator & Judge Tokens

- The backend reads `TWINFORGE_OPERATOR_TOKEN` (or `OPERATOR_TOKEN`) and `TWINFORGE_JUDGE_TOKEN` (or `JUDGE_TOKEN`) from environment variables.
- Viewer routes (`GET /api/health`, `/api/state`, `/api/v2/state`, `/`, `/whatif`, `/evaluation`, `/replay`) work without a token.
- Control endpoints (`POST /api/scenarios/inject`, `/api/calibrate`, `/api/replay/*`, `/api/approval`, `/api/admin/*`) require a bearer token.
- **Security rule**: Default dev tokens (`twinforge-operator-dev` / `twinforge-judge-dev`) are **refused** whenever the app is configured or accessed outside `localhost`. For LAN or remote deployment, export strong tokens first:

```bash
export TWINFORGE_OPERATOR_TOKEN="<strong-random-operator-token>"
export TWINFORGE_JUDGE_TOKEN="<strong-random-judge-token>"
export TWINFORGE_LAN_HOST="<server-hostname-or-ip>"
docker compose up --build
```

---

## Quick Start (Without Docker)

### Prerequisites
- Python 3.12 (`pip install -r requirements.txt -r Backend/requirements.txt`)
- Node.js 20+ (`cd Frontend && npm install`)

### Run Backend + Frontend
```bash
# Terminal 1 — Real AI/ML FastAPI backend on :8000
make backend-aiml

# Terminal 2 — Vite dev server on :5173 (proxies /api and /ws -> :8000)
make frontend
```

Or run both together via:

```bash
make dev
```

For operator/judge controls in local UI development, configure `Frontend/.env.local` (gitignored):

```env
VITE_API_TOKEN=twinforge-operator-dev
```

### Offline Data, Training, Evaluation & Tests
```bash
make test       # AI/ML unit and integration tests
make evaluate   # Held-out A1/A2/A3 benchmark evaluation -> results/
python3 scripts/eval_ood.py --seeds 20 --workers 4   # Zero-shot & calibrated OOD + NASA IMS
```

---

## Demo Walkthrough

1. **Normal & Heavy-Load Baseline (`/`)**: Watch `Normal operation` with nominal signals, then inject `High load (normal)` from Controls / Judge Console (`J`) — load-conditioned baselines suppress false alarms when load rises alone.
2. **Fault Injection & Diagnosis (`/`)**: Inject `Bearing wear` (or `Cavitation`, `Overheating`, `Seal leakage`). Observe Mahalanobis/CUSUM detection, causal root-cause graph highlight, calibrated top-3 fault candidates, and RUL `[P10, P50, P90]` band tightening.
3. **Healthy Asset Calibration & Envelope Check (`/`)**: Under normal operation, run **Calibrate Asset** in the Controls tab; the header updates from `Not calibrated` to `Calibrated`. Faulty or drifting windows are refused with an explanation; load/ambient excursions trigger `Outside calibrated envelope`.
4. **What-If & Maintenance Decision (`/whatif`)**: Adjust load, ambient temperature, extra damage, and repair-timing levers to compare cost/downtime sensitivity and act-by deadlines.
5. **Approval Workflow (`/`)**: Approve, modify (with reason), or reject a recommendation on the Decision rail; approved repairs schedule a work order that visibly resets component health and records in the audit trail.
6. **Sensor Disruption Resilience (`/`)**: Inject `Sensor drift`, `Sensor stuck`, or `Sensor dropout`; diagnosis isolates `sensor_fault` and masks contaminated residuals rather than misreporting critical pump failure.
7. **Evidence & Replay (`/evaluation`, `/replay`)**: Inspect offline vs live metrics, reliability curve, OOD zero-shot vs calibrated CIs, NASA IMS bearing transfer results, and historical failure early-warning replay.

---

## Known Limitations

- **Zero-shot domain shift**: Without running `Engine.calibrate` (`POST /api/calibrate`) on a healthy baseline window from a new pump rig, shifted pump geometry/offsets elevate zero-shot false-alarm rates (`results/metrics_ood.json`).
- **Narrow calibration envelopes**: If calibration telemetry spans a narrow load/ambient band, live operation outside those bounds flags `Outside calibrated envelope` and baseline predictions extrapolate linearly.
- **Public dataset channel mismatch**: The included NASA IMS Set 2 bearing run-to-failure evaluation has vibration-only 10-minute snapshots under constant radial load with missing thermal/flow channels (`docs/ood_and_public_evaluation.md`).
- **Local auth defaults**: Default operator/judge tokens work strictly on `localhost` and must be replaced via environment variables on any non-localhost host.
