# ADR-0001: Choice of Centrifugal Water Pump as the Monitored Asset

- **Status**: Accepted
- **Date**: 2026-12-15

## Context

Problem Statement `GITACVPS002` requires selecting one critical infrastructure asset class with enough measurable state variables, gradual degradation modes, and component dependencies for meaningful monitoring, prediction, and simulation.

## Decision

Select a **Centrifugal Water Pump** (`centrifugal_pump_01`) modeled with `9` linked components (`motor`, `coupling`, `shaft`, `bearing`, `impeller`, `volute_casing`, `wear_rings`, `mechanical_seal`, `suction_line`) and `11` telemetry/context channels.

## Consequences

- **Positive**: Clear affinity-law and thermal physics (`load`, `ambient_temp` → `rpm`, `flow_rate`, `discharge_pressure`, `motor_current`, temperatures), four distinct gradual failure modes (`bearing_wear`, `cavitation`, `overheating`, `seal_leakage`), and intuitive upstream-to-downstream fault propagation (`motor → coupling → shaft → bearing/impeller/seal`, `suction_line → impeller`).
- **Trade-off**: Public run-to-failure pump datasets with long gradual wear timelines are scarce, so primary evaluation relies on a physics-based synthetic generator with explicit randomized run variations.
