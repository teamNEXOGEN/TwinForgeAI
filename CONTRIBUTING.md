# Contributing to TwinForgeAI

Thank you for contributing to **TwinForgeAI** (`GITACVPS002`).

## Core Engineering Rules
1. **No Future Leakage**: Preprocessing and streaming inference in `src/twinforge/` must remain strictly backward-looking.
2. **Truth Separation**: Ground-truth columns (`damage`, `fault`, `failed`) must never enter `preprocess/`, `state/`, `anomaly/`, `predict/`, `twin/`, `whatif/`, or `decide/`. Only `evaluate/` and `simulate/` read truth.
3. **Immutable What-If Projections**: Counterfactual scenarios must run exclusively on `TwinState.snapshot()` copies and never mutate live twin history.
4. **Human-Reviewed Actions**: Maintenance recommendations must carry explicit reasons, cost tradeoffs, and `pending_engineer_review` status.

## Running Checks Before Commit
```bash
PYTHONPATH=src:. python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPATH=src:. python3 -m unittest discover -s tests/integration -p "test_*.py"
```
