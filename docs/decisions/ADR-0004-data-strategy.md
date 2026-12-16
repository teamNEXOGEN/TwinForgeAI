# ADR-0004: Synthetic Data Generation & Zero-Leakage Split Strategy

- **Status**: Accepted
- **Date**: 2026-12-15

## Context

Controlled faults, known onset times, and ground-truth failure timestamps are required to score A1/A2/A3 performance and stress tests (PS §3, §4.5, §10).

## Decision

Generate telemetry and truth in two separate DataFrames via `simulate/generator.py`, randomizing degradation shape (`linear`, `power`, `step`, `load_driven`), exponent, and ±15% true fault effect sizes per run. Partition seeds strictly: `1–3` training, `101` validation, `201+` held-out test. Enforce truth-column stripping inside `ingest/schema.py` and `Engine.ingest()`.

## Consequences

- **Positive**: Reproducible runs per seed, guaranteed isolation of `data/truth/`, and protection against models memorizing fixed simulator constants.
- **Trade-off**: Performance on real SCADA assets may differ and is disclosed as a limitation.
