"""Stream a CSV replay file into the running API in chronological batches."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.ingest import load_telemetry_csv
from twinforge.utils import configure_logging


def _post(url: str, body: object) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Stream a replay CSV into POST /api/telemetry.")
    parser.add_argument("--csv", type=Path, default=ROOT / "data" / "replay" / "scenario_bearing_wear.csv")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--chunk", type=int, default=15)
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "backend" / "replay_client.log")
    df = load_telemetry_csv(args.csv)
    base = args.url.rstrip("/")

    _post(f"{base}/api/reset", {})
    for i in range(0, len(df), args.chunk):
        part = df.iloc[i : i + args.chunk].copy()
        part["timestamp"] = part["timestamp"].map(lambda t: t.isoformat())
        snap = _post(f"{base}/api/telemetry", part.to_dict("records"))
        logger.info("Sent batch up to %s", snap.get("timestamp"))
        if args.delay > 0:
            time.sleep(args.delay)
    print(f"Streamed {len(df)} rows from {args.csv.name} to {base}.")


if __name__ == "__main__":
    main()
