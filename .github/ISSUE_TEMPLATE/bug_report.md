---
name: Bug Report
about: Report a defect in TwinForgeAI (pipeline, backend, dashboard, or simulator)
title: "[Bug] "
labels: bug
---

## Summary
Clear description of the bug and which component (`src/twinforge`, `config`, `scripts`, `mock`, `tests`) is affected.

## Steps to Reproduce
1. Scenario / seed / command run:
2. Input payload or CSV:
3. Observed behaviour / stack trace:

## Expected Behaviour
What should happen instead (include expected status codes, alert state, or quality flag).

## Leakage & Causality Check
- [ ] Does this issue involve ground truth (`data/truth/`) or future timestamps?
- [ ] Tested on Python 3.12+ / Node 22+ locally
