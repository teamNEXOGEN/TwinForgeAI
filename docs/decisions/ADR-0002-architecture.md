# ADR-0002: Single-Process Causal Architecture

- **Status**: Accepted
- **Date**: 2026-12-15

## Context

The system must run reliably offline on a single laptop (PS §5) with sub-second state synchronization, zero future-data leakage, and clean separation between evaluation ground truth and the prediction pipeline.

## Decision

Use a single-process Python `Engine` (`src/twinforge/engine.py`) owning the rolling buffer (`1500` samples), `TwinState`, and SQLite `Store`, exposed via thin REST/WebSocket routes (or standalone `mock/mock_server.js` for frontend-only runs).

## Consequences

- **Positive**: No message broker or microservices overhead; tests, scripts, and API call the exact same `Engine` object; backward-only `merge_asof` and trailing rolling windows prevent future leakage by construction.
- **Trade-off**: Live API deployments must run with `1` worker process so in-memory state stays consistent.
