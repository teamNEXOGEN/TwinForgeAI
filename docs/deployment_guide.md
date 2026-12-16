# Deployment Guide

TwinForgeAI is designed to run **offline on a single laptop** (Linux or Windows) with zero external API or cloud dependencies (PS §5).

## Option 1: Standalone Mock API Server (Zero Python/DB Setup)

```bash
node mock/mock_server.js
# Listening on http://127.0.0.1:8000 (REST + WS /ws/state)
```

Optional environment overrides:
- `MOCK_HOST` (default `127.0.0.1`)
- `MOCK_PORT` (default `8000`)

## Option 2: Python ML Package & Engine

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Run the pipeline verification or evaluation scripts against `src/twinforge`:

```bash
PYTHONPATH=src python3 scripts/evaluate.py
```

## Option 3: Single-Worker Backend Server (When `backend/` Branch Is Merged)

> Important: Keep `--workers 1` and disable `--reload` during live demos because `Engine` maintains live `TwinState` and `rolling_buffer` in memory.

```bash
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1
```
