"""Seed demo maintenance records and initial healthy telemetry into the API."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.ingest import load_maintenance_csv
from twinforge.simulate import generate_pump


def _post(url: str, body: object) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed initial pump telemetry and maintenance history.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    _post(f"{base}/api/reset", {})

    maint_path = ROOT / "data" / "maintenance_history.csv"
    records = (
        load_maintenance_csv(maint_path)
        if maint_path.exists() and maint_path.stat().st_size > 0
        else [{"ts": "2026-12-20T09:00:00", "component": "bearing", "work": "bearing lubrication"}]
    )
    for rec in records:
        _post(f"{base}/api/maintenance", rec)

    df, _ = generate_pump(hours=2, seed=1)
    df["timestamp"] = df["timestamp"].map(lambda t: t.isoformat())
    snap = _post(f"{base}/api/telemetry", df.to_dict("records"))
    print(f"Seeded {len(records)} maintenance record(s) and {len(df)} samples at {snap['timestamp']}.")


if __name__ == "__main__":
    main()
