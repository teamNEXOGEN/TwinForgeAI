"""Feed a CSV (or a built-in demo) of sensor readings into POST /api/telemetry, like a real plant gateway would.

  python scripts/replay_client.py --csv data.csv --interval 0.5
CSV columns: vibration_mm_s,bearing_temp_c,motor_current_a,discharge_pressure_bar,suction_pressure_bar,flow_m3h,load_pct,ambient_temp_c
Without --csv a synthetic bearing-wear run is generated."""
import argparse
import csv
import math
import time

import httpx

FIELDS = ["vibration_mm_s", "bearing_temp_c", "motor_current_a", "discharge_pressure_bar", "suction_pressure_bar", "flow_m3h", "load_pct", "ambient_temp_c"]


def demo_rows(n=80):
    for i in range(n):
        load = 60 + 10 * math.sin(i / 7)
        wear = max(0, i - 20) / 60
        yield {"vibration_mm_s": 2.0 + 0.02 * load / 10 + 5 * wear + 0.05 * math.sin(i), "bearing_temp_c": 52 + 0.1 * load + 18 * wear + 0.2 * math.cos(i),
               "motor_current_a": 38 + 0.08 * load + 0.1 * math.sin(i * 2), "discharge_pressure_bar": 5.2 - 0.01 * math.cos(i), "suction_pressure_bar": 1.7 + 0.01 * math.sin(i),
               "flow_m3h": 118 + 0.3 * math.sin(i), "load_pct": load, "ambient_temp_c": 28}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--csv")
    ap.add_argument("--interval", type=float, default=0.2)
    a = ap.parse_args()
    if a.csv:
        with open(a.csv, newline="") as f:
            rows = [{k: (float(v) if v not in ("", None) else None) for k, v in r.items() if k in FIELDS} for r in csv.DictReader(f)]
    else:
        rows = list(demo_rows())
    with httpx.Client(base_url=a.base, timeout=5) as c:
        for i, row in enumerate(rows, 1):
            r = c.post("/api/telemetry", json=row)
            if r.status_code != 200:
                print(f"row {i}: HTTP {r.status_code} {r.text}"); continue
            s = r.json()
            print(f"{i:>4} status={s['status']:<8} risk={s['risk']:.2f} rul_p50={s['rul_hours']['p50']:.0f}h {s['diagnosis']['label'] if s['diagnosis'] else ''}")
            time.sleep(a.interval)


if __name__ == "__main__":
    main()
