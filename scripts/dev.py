"""Run Backend (AI/ML or simulated) and Frontend together without startup ECONNREFUSED."""

from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def _wait_backend(url: str, proc: subprocess.Popen, timeout_s: float = 45.0) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Backend exited early with code {proc.returncode}")
        try:
            with opener.open(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for backend at {url}")


def main() -> int:
    engine = os.environ.get("TWINFORGE_ENGINE", "twinforge")
    backend_port = os.environ.get("TWINFORGE_PORT", "8000")
    frontend_port = os.environ.get("VITE_PORT", "5173")

    env = os.environ.copy()
    env["TWINFORGE_ENGINE"] = engine
    env["VITE_PROXY_TARGET"] = f"http://127.0.0.1:{backend_port}"
    env.setdefault(
        "VITE_API_TOKEN",
        env.get("TWINFORGE_OPERATOR_TOKEN") or env.get("OPERATOR_TOKEN") or "twinforge-operator-dev",
    )

    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        backend_port,
    ]
    frontend_cmd = ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", frontend_port]

    print(f"[dev] Starting Backend (TWINFORGE_ENGINE={engine}) on :{backend_port}...")
    bp = subprocess.Popen(backend_cmd, cwd=str(ROOT / "Backend"), env=env)
    fp: subprocess.Popen | None = None

    def _shutdown(*_args) -> None:
        for p in (fp, bp):
            if p is not None and p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        _wait_backend(f"http://127.0.0.1:{backend_port}/api/health", bp)
        print(f"[dev] Backend ready. Starting Frontend on :{frontend_port}...")
        fp = subprocess.Popen(frontend_cmd, cwd=str(ROOT / "Frontend"), env=env)
        while bp.poll() is None and fp.poll() is None:
            time.sleep(0.5)
        return fp.returncode if fp.poll() is not None else (bp.returncode or 0)
    finally:
        _shutdown()
        for p in (fp, bp):
            if p is not None:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    sys.exit(main())
