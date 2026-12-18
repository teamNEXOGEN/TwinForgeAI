"""Quick post-deploy check: python scripts/smoke_test.py [--base http://localhost:8000]. Exit code 0 = healthy."""
import argparse
import sys

import httpx

CHECKS = ["/api/health", "/api/state", "/api/components", "/api/forecast", "/api/recommendation", "/api/events",
          "/api/metrics", "/api/scenarios", "/api/failure-modes", "/api/graph", "/api/maintenance", "/api/replay/status"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    base = ap.parse_args().base.rstrip("/")
    bad = 0
    with httpx.Client(timeout=5) as c:
        for path in CHECKS:
            try:
                r = c.get(base + path)
                ok = r.status_code == 200
            except httpx.HTTPError as exc:
                ok, r = False, exc
            print(("PASS" if ok else "FAIL"), path, "" if ok else r)
            bad += not ok
        w = c.post(base + "/api/whatif", json={"load_delta_pct": 10})
        print(("PASS" if w.status_code == 200 else "FAIL"), "POST /api/whatif"); bad += w.status_code != 200
    print("\nALL GOOD" if not bad else f"\n{bad} check(s) failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
