## Summary
Briefly describe the change and which PS requirement / challenge (`A1`, `A2`, `A3`, or stress test `S1`–`S7`) it addresses.

## Changes Made
-

## Verification Checklist
- [ ] Unit & integration tests pass (`pytest` or `python3 -m unittest discover -s tests`)
- [ ] No ground-truth leakage (`test_no_leakage.py`) and no future-data leakage (`test_causality.py`)
- [ ] Heavy load on healthy pump still raises zero alerts (`test_high_load_not_anomalous.py`)
- [ ] Any new assumptions (cost units, functional limits, what-if laws) are clearly documented
