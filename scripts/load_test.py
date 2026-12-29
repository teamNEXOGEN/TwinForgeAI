"""HTTP load test against TwinForgeAI API state and what-if endpoints."""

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

from twinforge.evaluate import latency_summary
from twinforge.utils import configure_logging


def _call(url: str, body: dict | None = None) -> int:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()
        return int(resp.status)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load-test TwinForgeAI REST endpoints.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--requests", type=int, default=50)
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "backend" / "load_test.log")
    base = args.url.rstrip("/")
    state_ms, whatif_ms = [], []

    for _ in range(args.requests):
        t0 = time.perf_counter()
        _call(f"{base}/api/state")
        state_ms.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        _call(f"{base}/api/whatif", {"component": "bearing", "load_factor": 1.3})
        whatif_ms.append((time.perf_counter() - t1) * 1000.0)

    res = {
        "state": latency_summary(state_ms, target_ms=1000.0),
        "whatif": latency_summary(whatif_ms, target_ms=2000.0),
    }
    logger.info("Load test summary: %s", res)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
