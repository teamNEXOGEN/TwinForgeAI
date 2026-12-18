# Fresh-Clone Setup Guide (Linux & Windows)

## Prerequisites

- Python `3.12+` (with `venv` and `pip`)
- Node.js `22+` / `npm` (for `mock/mock_server.js` or frontend)
- Git

## 1. Python Environment

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Windows PowerShell
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## 2. Verify Core Package & Config

```bash
PYTHONPATH=src python3 -c "from twinforge import Engine; e = Engine(); print(e.profile['asset_id'])"
# Expected: centrifugal_pump_01
```

## 3. Run Standalone Mock Server (No Backend Required)

```bash
node mock/mock_server.js
# Listening at http://127.0.0.1:8000
```
