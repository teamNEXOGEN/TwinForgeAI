"""Live deployment smoke test for TwinForgeAI.

Verifies that:
1. GET /api/health returns 200 with engine='twinforge' and is_fallback=False.
2. React SPA routes /, /whatif, /evaluation, and /replay return 200 with the built HTML shell.
3. Core API endpoints (/api/v2/state, /api/calibration) respond 200 cleanly.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request


SPA_ROUTES = ("/", "/whatif", "/evaluation", "/replay")


def _fetch(url: str, timeout: float = 5.0) -> tuple[int, str, dict[str, str]]:
    req = urllib.request.Request(url, headers={"Accept": "text/html,application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = int(resp.status)
        body = resp.read().decode("utf-8", errors="replace")
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return status, body, headers


def wait_for_health(base_url: str, timeout_s: float = 60.0) -> dict:
    deadline = time.monotonic() + timeout_s
    health_url = f"{base_url.rstrip('/')}/api/health"
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            status, body, _ = _fetch(health_url, timeout=4.0)
            if status == 200:
                payload = json.loads(body)
                return payload
        except Exception as exc:
            last_err = exc
        time.sleep(1.5)
    raise RuntimeError(f"Timed out waiting for {health_url}: {last_err}")


def run_smoke(base_url: str, timeout_s: float = 60.0) -> None:
    base = base_url.rstrip("/")
    health = wait_for_health(base, timeout_s=timeout_s)

    if health.get("is_fallback") is not False:
        raise AssertionError(f"Expected is_fallback=false, got {health.get('is_fallback')!r} ({health})")
    if health.get("engine") != "twinforge":
        raise AssertionError(f"Expected engine='twinforge', got {health.get('engine')!r}")
    if health.get("status") != "ok":
        raise AssertionError(f"Expected health status='ok', got {health.get('status')!r}")
    print(f"[PASS] /api/health: status={health['status']}, engine={health['engine']}, is_fallback={health['is_fallback']}")

    for api_path in ("/api/v2/state", "/api/calibration"):
        status, body, _ = _fetch(f"{base}{api_path}")
        if status != 200:
            raise AssertionError(f"Expected 200 for {api_path}, got {status}")
        json.loads(body)
        print(f"[PASS] {api_path}: 200 valid JSON")

    for route in SPA_ROUTES:
        url = f"{base}{route}"
        status, body, _ = _fetch(url)
        if status != 200:
            raise AssertionError(f"Expected HTTP 200 for {route}, got {status}")
        if '<div id="root"' not in body and "TwinForgeAI" not in body:
            raise AssertionError(f"Route {route} did not return built frontend HTML shell")
        print(f"[PASS] {route}: 200 SPA shell loaded")


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test live TwinForgeAI Docker/local stack.")
    parser.add_argument("--base-url", default="http://localhost:5173", help="Frontend/proxy base URL")
    parser.add_argument("--timeout", type=float, default=60.0, help="Seconds to wait for /api/health")
    args = parser.parse_args()

    try:
        run_smoke(args.base_url, timeout_s=args.timeout)
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print("All smoke checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
