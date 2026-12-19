"""Quick post-deploy check: python3 Backend/scripts/smoke_test.py [--base http://localhost:8000]. Exit code 0 = healthy."""
import argparse
import json
import sys
import urllib.error
import urllib.request

CHECKS = [
    "/api/health",
    "/api/state",
    "/api/components",
    "/api/forecast",
    "/api/recommendation",
    "/api/events",
    "/api/metrics",
    "/api/scenarios",
    "/api/failure-modes",
    "/api/graph",
    "/api/maintenance",
    "/api/replay/status",
]


def _request(url: str, body: dict | None = None) -> tuple[int, str]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")
    with opener.open(req, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    base = ap.parse_args().base.rstrip("/")
    bad = 0
    for path in CHECKS:
        try:
            code, _ = _request(base + path)
            ok, err = code == 200, ""
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            ok, err = False, str(exc)
        print(("PASS" if ok else "FAIL"), path, err)
        bad += not ok
    try:
        code, _ = _request(base + "/api/whatif", {"load_delta_pct": 10})
        ok_w, err_w = code == 200, ""
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        ok_w, err_w = False, str(exc)
    print(("PASS" if ok_w else "FAIL"), "POST /api/whatif", err_w)
    bad += not ok_w
    print("\nALL GOOD" if not bad else f"\n{bad} check(s) failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
