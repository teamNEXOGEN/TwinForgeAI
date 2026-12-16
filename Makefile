PYTHON ?= python3
PYTHONPATH ?= src

.PHONY: help setup data train replay evaluate stress test integration clean

help:
	@echo "TwinForgeAI targets:"
	@echo "  setup        Install dependencies from requirements.txt"
	@echo "  data         Generate synthetic pump telemetry and truth files"
	@echo "  train        Fit healthy Ridge baseline and residual sigmas"
	@echo "  replay       Run scenario replays and historical twin audit"
	@echo "  evaluate     Run held-out evaluation benchmarks (A1/A2/A3)"
	@echo "  stress       Run S1-S7 stress tests, robustness, and latency checks"
	@echo "  test         Run all unit and integration tests"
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
