# Git Workflow & Branching Rules

## Branch Structure

- `Research`: Problem analysis, methodology, architecture diagrams, docs, presentation (no code).
- `AiMl`: `src/twinforge/`, `config/`, `data/`, `models/`, `scripts/`, `notebooks/`, `tests/`, `results/`.
- `Backend`: FastAPI app, API tests, deployment scripts.
- `Frontend`: React + Vite + Plotly UI, unit/e2e tests, `mock/`.
- `main`: Integrated repository combining all four branches.

## Working Rules

1. Keep `main` runnable at all times; develop on short feature branches (`feat/a1-anomaly`, `feat/pump-whatif`, etc.).
2. Require at least one reviewer and passing tests before merging PRs.
3. Use concise imperative commit prefixes (`predict: add RUL interval`, `anomaly: add cavitation signature`).
4. Never commit `*.db`, `.venv/`, `node_modules/`, large generated artifacts, or ground truth into pipeline code.
5. **Event Rule (Niyam 02)**: Confirm with organisers what design/config/data artifacts may be brought vs. written fresh after kickoff.
