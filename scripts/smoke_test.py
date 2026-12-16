"""End-to-end HTTP API smoke test verifying status codes and core responses."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.simulate import generate_pump


def _request(url: str, method: str = "GET", body: object = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return int(err.code), json.loads(err.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-test TwinForgeAI REST API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    assert _request(f"{base}/health")[0] == 200
    assert _request(f"{base}/api/reset", "POST", {})[0] == 200

    df, _ = generate_pump(hours=1, seed=8)
    rows = df.assign(timestamp=df["timestamp"].map(lambda t: t.isoformat())).to_dict("records")
    assert _request(f"{base}/api/telemetry", "POST", rows)[0] == 200
    assert _request(f"{base}/api/telemetry", "POST", rows)[0] == 409
    assert _request(f"{base}/api/whatif", "POST", {"component": "bearing", "load_factor": 9})[0] == 422
    assert _request(f"{base}/api/whatif", "POST", {"component": "bearing", "load_factor": 1.3})[0] == 200
    assert _request(f"{base}/api/state")[0] == 200
    assert _request(f"{base}/api/events")[0] == 200
    print(f"Smoke test passed against {base}.")


if __name__ == "__main__":
    main()
