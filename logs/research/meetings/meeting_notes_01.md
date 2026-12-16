# Research Meeting Notes 01 — Asset Selection & Baseline Design

- **Focus**: Problem Statement `GITACVPS002` — Asset scoping, truth separation, and healthy baseline regression

## Decisions Recorded
1. **Target Asset**: Selected industrial centrifugal water pump (`centrifugal_pump_01`) modeled across `9` components (`motor`, `coupling`, `shaft`, `bearing`, `impeller`, `volute_casing`, `wear_rings`, `mechanical_seal`, `suction_line`) and `11` telemetry signals (`2` context + `9` health).
2. **Baseline Modeling**: Selected per-signal `Ridge(alpha=1e-3)` over `[load, load^2, ambient_temp]` trained exclusively on healthy synthetic runs (`seeds=[1, 2, 3]`) so elevated operating load does not trigger false alarms (`high_load_normal` rule).
3. **Truth Separation**: Enforced column stripping (`damage`, `fault`, `failed`) at `ingest/` so no runtime module ever touches ground truth; reserved `evaluate/` and `simulate/` as the sole truth consumers.
