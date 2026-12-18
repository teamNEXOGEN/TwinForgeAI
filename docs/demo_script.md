# Five-Minute Demonstration Script (`Blueprint §15.2`)

| Time | Speaker | Screen | Key Message |
|---|---|---|---|
| `0:00–0:30` | `M3` | Title & Pump Schematic | Who operates the centrifugal water pump, failure cost, and what TwinForgeAI answers. |
| `0:30–1:10` | `M5` | Normal & High-Load Replay | "Load changes, expected values follow, zero false alerts." |
| `1:10–2:00` | `M3` | Inject `bearing_wear` / `cavitation` | Anomaly score rises, affected component highlighted, likely source and functional limits shown. |
| `2:00–2:50` | `M1` | Risk & RUL Panel | Degradation index trend, heuristic RUL range, causal window used; then display-only truth overlay. |
| `2:50–3:40` | `M1` | What-If & Recommendation | Raise load or delay repair; compare `hours_to_limit`; read recommendation, reasons, and assumptions. |
| `3:40–4:15` | `M4` | Disconnect Sensor (`sensor_fault`) | Twin reports `NO DATA` / `unknown` and `CHECK_SENSORS` — never healthy. |
| `4:15–5:00` | `M2` | Evaluation Table | Measured A1/A2/A3 metrics, latency, honest limitations, and next steps. |

## Prepared Judge Q&A

- **How is the twin updated?** Each incoming batch is validated, compared with Ridge expected values, scored, and written through one causal `update()` function.
- **How do you decide abnormal?** Residual from expected behaviour for the current load/ambient, scaled by healthy validation spread $\sigma$, persisting for `10` samples.
- **How is risk estimated?** Robust `Theil-Sen` trend of the trailing degradation index toward `1.0`; slope uncertainty gives a heuristic RUL range and horizon risk score.
- **Did ground truth leak?** No — `ingest/schema.py` strips truth columns and `data/truth/` is read only by `evaluate/`.
- **Can you give the exact failure time?** No — we report an estimate and heuristic range under stated continuation conditions.
