PYTHON ?= python3
PYTHONPATH ?= src

.PHONY: help setup data train replay evaluate stress test integration clean backend backend-aiml frontend dev

help:
	@echo "TwinForgeAI targets:"
	@echo "  setup        Install dependencies from requirements.txt"
	@echo "  data         Generate synthetic pump telemetry and truth files"
	@echo "  train        Fit healthy Ridge baseline and residual sigmas"
	@echo "  replay       Run scenario replays and historical twin audit"
	@echo "  evaluate     Run held-out evaluation benchmarks (A1/A2/A3)"
	@echo "  stress       Run S1-S7 stress tests, robustness, and latency checks"
	@echo "  test         Run all unit and integration tests"
	@echo "  backend      Start FastAPI backend (explicit fallback simulator) on :8000"
	@echo "  backend-aiml Start FastAPI backend (default AI/ML twinforge engine) on :8000"
	@echo "  frontend     Start Vite frontend dev server on :5173"
	@echo "  dev          Start backend-aiml first, then frontend cleanly together"
	@echo "  clean        Remove Python bytecode caches"

setup:
	$(PYTHON) -m pip install -r requirements.txt

data:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/generate_pump_data.py

train:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/train_baseline.py

replay:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/replay.py
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/run_digital_twin_replay.py

evaluate:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/evaluate.py

stress:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/run_stress_tests.py
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/run_robustness_tests.py
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/benchmark_latency.py

test:
	PYTHONPATH=$(PYTHONPATH):. $(PYTHON) -m unittest discover -s tests -p "test_*.py" -v
	PYTHONPATH=$(PYTHONPATH):. $(PYTHON) -m unittest discover -s tests/integration -p "test_*.py" -v

integration:
	PYTHONPATH=$(PYTHONPATH):. $(PYTHON) -m unittest discover -s tests/integration -p "test_*.py" -v

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +

backend:
	cd Backend && TWINFORGE_ENGINE=fallback $(PYTHON) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend/app

backend-aiml:
	cd Backend && $(PYTHON) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend/app

frontend:
	cd Frontend && npm run dev -- --host 0.0.0.0 --port 5173

dev:
	$(PYTHON) scripts/dev.py
