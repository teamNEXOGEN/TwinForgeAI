"""Exercise pump stress and failure-mode injection scenarios via the API."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.utils import configure_logging


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Inject all pump stress scenarios into the API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "backend" / "stress_backend.log")
    base = args.url.rstrip("/")

    for scen in (
        "normal_operation",
        "high_load_normal",
        "bearing_wear",
        "cavitation",
        "overheating",
        "seal_leakage",
        "sensor_fault",
    ):
        snap = _post(f"{base}/api/scenarios/inject", {"scenario": scen})
        alerts = [k for k, v in snap["components"].items() if v["alert"]]
        logger.info("Scenario %-18s -> alerts=%s", scen, alerts)
        print(f"{scen:18s} -> alerts={alerts}")

    _post(f"{base}/api/reset", {})


if __name__ == "__main__":
    main()
