# Stress Test Report (S1–S7)

| ID | Description | Passed | Details |
|---|---|---|---|
| S1 | Abnormal condition: sudden offset on one component -> Alert on that component | True | bearing alert=True |
| S2 | Degradation sequence -> Index, risk rise; RUL falls before failure | True | rul_40h=21.5h, rul_50h=16.8h, index=0.8104 |
| S3 | Sensor/data disruption: sensor lost -> Unknown and CHECK_SENSORS, not healthy | True | quality=unknown, action=CHECK_SENSORS |
| S4 | Heavy load, healthy -> No alert | True | alerts=[] |
| S5 | Stuck and out-of-range values -> Flagged and ignored | True | vib=stuck, temp=out_of_range |
| S6 | Old timestamps -> Rejected | True | old_timestamp_rejected=True |
| S7 | Extreme ambient what-if -> Consistent change, extrapolation noted | True | load=1.608, extrapolating=True, peak=1.5 |
