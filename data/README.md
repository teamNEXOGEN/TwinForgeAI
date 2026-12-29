# TwinForgeAI Data Directory (`data/`)

## Directory Separation Rules (PS §4.5, Blueprint §1.6 & §5.5)

| Folder | Contents | Who Reads / Writes It |
|---|---|---|
| `data/raw/` | Raw unedited input telemetry streams (before alignment/validation) | Read by `ingest/` and `preprocess/` |
| `data/processed/` | Cleaned, backward-aligned (`60 s` grid) tables and per-signal quality flags (`ok`, `missing`, `out_of_range`, `stuck`) | Written by `preprocess/`; read by `state/` & diagnostics |
| `data/synthetic/` | Seeded healthy training (`seed001`–`003`), validation (`seed101`), and held-out test (`seed201`) telemetry | Read by training & evaluation scripts |
| `data/replay/` | Pump scenario telemetry CSVs (no ground-truth columns) for API / Engine replay | Read by `scripts/replay_client.py` & tests |
| `data/truth/` | Ground-truth `damage`, `fault`, and `failed` columns (`truth_*.csv`) | **Read ONLY by `evaluate/` and evaluation scripts — NEVER imported or read by the prediction pipeline** |
| `data/maintenance_history.csv` | Component maintenance timestamps and work descriptions (filtered causally by `ts <= current_time`) | Read by `decide/` & `Engine` |
| `data/twinforge.db` | SQLite database (`state_history`, `events`, `snapshots` tables; git-ignored at runtime) | Read/written by `storage/db.py` |

## Leakage Prevention Checklist

1. `ingest/schema.py` (`assert_not_truth_path()`) raises `ValueError` if any pipeline loader attempts to read from `data/truth/` or `*_truth.csv` / `truth_*.csv`.
2. `strip_truth_columns()` drops `damage`, `fault`, `failed`, `failure_time`, `time_to_failure`, `rul`, and `true_rul` if accidentally present.
3. Preprocessing (`align()`, `validate()`) is strictly causal (`merge_asof(..., direction="backward")`, trailing rolling windows only).
4. Training (`seeds 1–3`), validation (`seed 101`), and held-out testing (`seeds 201+`) are separated by full run, never by random row splits.
