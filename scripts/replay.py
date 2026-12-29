"""Replay a synthetic pump scenario into the running API in chronological chunks."""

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

from twinforge import Engine
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump
from twinforge.utils import configure_logging


def _post(base_url: str, route: str, body: object) -> dict:
    req = urllib.request.Request(
        base_url.rstrip("/") + route,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay synthetic pump telemetry into the API.")
    parser.add_argument("--fault", choices=[*PUMP_FAULT_MODES, "none"], default="bearing_wear")
    parser.add_argument("--hours", type=float, default=72.0)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--chunk", type=int, default=15)
    parser.add_argument("--delay", type=float, default=0.1)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--local", action="store_true", help="Run against in-process Engine instead of HTTP API.")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "replay.log")
    fault = None if args.fault == "none" else args.fault

    df, truth = generate_pump(hours=args.hours, seed=args.seed, fault=fault, onset_h=24, fail_h=66)
    truth_out = ROOT / "data" / "truth" / "replay_truth.csv"
    truth_out.parent.mkdir(parents=True, exist_ok=True)
    truth.to_csv(truth_out, index=False)  # Never sent to the API or Engine.

    if args.local:
        engine = Engine()
        for i in range(0, len(df), args.chunk):
            part = df.iloc[i : i + args.chunk]
            snap = engine.ingest(part.to_dict("records"))
        logger.info("Local replay finished at %s", snap["timestamp"])
        print(snap["timestamp"], {k: v["health"] for k, v in snap["components"].items()})
        return

    _post(args.url, "/api/reset", {})
    for i in range(0, len(df), args.chunk):
        part = df.iloc[i : i + args.chunk].copy()
        part["timestamp"] = part["timestamp"].map(lambda t: t.isoformat())
        snap = _post(args.url, "/api/telemetry", part.to_dict("records"))
        health_map = {k: v["health"] for k, v in snap["components"].items()}
        print(snap["timestamp"], health_map)
        if args.delay > 0:
            time.sleep(args.delay)
    logger.info("HTTP replay finished for fault=%s seed=%d", args.fault, args.seed)


if __name__ == "__main__":
    main()
