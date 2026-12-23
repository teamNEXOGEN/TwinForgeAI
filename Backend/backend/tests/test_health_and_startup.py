"""Startup fail-fast, ALLOW_DEGRADED=1, fallback rename, and /api/health model metadata tests."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_admin import health as health_endpoint
from app.config import Settings, load_settings
from app.main import create_app


MODELS_SRC = Path(__file__).resolve().parents[3] / "models"
BACKEND_DIR = Path(__file__).resolve().parents[2]


async def _run_lifespan_health(app) -> dict:
    async with app.router.lifespan_context(app):
        return health_endpoint(
            settings=app.state.settings,
            engine=app.state.engine,
            repo=app.state.repo,
            manager=app.state.manager,
        )


class TestHealthAndStartup(unittest.TestCase):
    def test_default_engine_is_twinforge_without_flags(self) -> None:
        s = load_settings(Path("/tmp/nonexistent_twinforge_cfg.yaml"), env={})
        self.assertEqual(s.engine, "twinforge")
        s_fb = load_settings(Path("/tmp/nonexistent_twinforge_cfg.yaml"), env={"TWINFORGE_ENGINE": "fallback"})
        self.assertEqual(s_fb.engine, "fallback")
        with self.assertRaises(Exception):
            Settings(engine="simulated")

    def test_health_reports_models_sha256_library_versions_and_uptime(self) -> None:
        settings = Settings(db_path=":memory:", autostart=False, seed=42)
        app = create_app(settings)
        body = asyncio.run(_run_lifespan_health(app))

        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["engine"], "twinforge")
        self.assertIn("uptime", body)
        self.assertIn("uptime_s", body)
        self.assertIn("scikit_learn", body)
        self.assertIn("numpy", body)

        models = {m["name"]: m for m in body["models"]}
        self.assertEqual(set(models), {"baseline_ridge", "fault_classifier", "rul_forecaster"})
        for name, entry in models.items():
            self.assertTrue(entry["loaded"], f"{name} should be loaded")
            self.assertTrue(bool(entry["version"]), f"{name} missing version")
            self.assertEqual(len(entry["sha256"]), 64, f"{name} sha256 invalid")

    def test_missing_model_fails_startup_unless_allow_degraded(self) -> None:
        with TemporaryDirectory() as tmp:
            shutil.copytree(MODELS_SRC, Path(tmp) / "models")
            models_dir = Path(tmp) / "models"
            (models_dir / "rul_forecaster.joblib").unlink()

            settings = Settings(db_path=":memory:", autostart=False, models_dir=str(models_dir))
            with patch.dict(os.environ, {"ALLOW_DEGRADED": ""}, clear=False):
                with self.assertRaises(RuntimeError) as ctx:
                    asyncio.run(_run_lifespan_health(create_app(settings)))
                self.assertIn("rul_forecaster", str(ctx.exception))

            with patch.dict(os.environ, {"ALLOW_DEGRADED": "1"}, clear=False):
                h = asyncio.run(_run_lifespan_health(create_app(settings)))
                self.assertEqual(h["status"], "degraded")
                models = {m["name"]: m for m in h["models"]}
                self.assertTrue(models["baseline_ridge"]["loaded"])
                self.assertTrue(models["fault_classifier"]["loaded"])
                self.assertFalse(models["rul_forecaster"]["loaded"])
                self.assertIsNone(models["rul_forecaster"]["sha256"])

    def test_corrupted_model_fails_startup_unless_allow_degraded(self) -> None:
        with TemporaryDirectory() as tmp:
            shutil.copytree(MODELS_SRC, Path(tmp) / "models")
            models_dir = Path(tmp) / "models"
            (models_dir / "baseline_ridge.joblib").write_bytes(b"corrupted-not-a-pickle")

            settings = Settings(db_path=":memory:", autostart=False, models_dir=str(models_dir))
            with patch.dict(os.environ, {"ALLOW_DEGRADED": ""}, clear=False):
                with self.assertRaises(RuntimeError) as ctx:
                    asyncio.run(_run_lifespan_health(create_app(settings)))
                self.assertIn("baseline_ridge", str(ctx.exception))

            with patch.dict(os.environ, {"ALLOW_DEGRADED": "1"}, clear=False):
                h = asyncio.run(_run_lifespan_health(create_app(settings)))
                self.assertEqual(h["status"], "degraded")
                models = {m["name"]: m for m in h["models"]}
                self.assertFalse(models["baseline_ridge"]["loaded"])
                self.assertTrue(models["fault_classifier"]["loaded"])
                self.assertTrue(models["rul_forecaster"]["loaded"])

    def test_explicit_fallback_engine_lists_models_unloaded(self) -> None:
        settings = Settings(engine="fallback", db_path=":memory:", autostart=False)
        h = asyncio.run(_run_lifespan_health(create_app(settings)))
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["engine"], "fallback")
        models = {m["name"]: m for m in h["models"]}
        self.assertEqual(set(models), {"baseline_ridge", "fault_classifier", "rul_forecaster"})
        for entry in models.values():
            self.assertFalse(entry["loaded"])

    def test_live_uvicorn_default_start_and_fail_fast_exit(self) -> None:
        with TemporaryDirectory() as tmp:
            shutil.copytree(MODELS_SRC, Path(tmp) / "models")
            bad_models = Path(tmp) / "models"
            (bad_models / "fault_classifier.joblib").write_bytes(b"corrupt")

            env_fail = os.environ.copy()
            env_fail["PYTHONPATH"] = f"{BACKEND_DIR.parent}:{BACKEND_DIR.parent / 'src'}:{BACKEND_DIR}"
            env_fail["TWINFORGE_MODELS_DIR"] = str(bad_models)
            env_fail["TWINFORGE_DB_PATH"] = ":memory:"
            env_fail.pop("ALLOW_DEGRADED", None)
            fail_proc = subprocess.run(
                [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8781"],
                cwd=str(BACKEND_DIR),
                env=env_fail,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertNotEqual(fail_proc.returncode, 0)
            self.assertIn("fault_classifier", fail_proc.stderr + fail_proc.stdout)

            # Live unflagged default server uses twinforge and reports /api/health models
            env_ok = os.environ.copy()
            env_ok["PYTHONPATH"] = env_fail["PYTHONPATH"]
            env_ok.pop("TWINFORGE_ENGINE", None)
            env_ok["TWINFORGE_DB_PATH"] = ":memory:"
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8782", "--log-level", "warning"],
                cwd=str(BACKEND_DIR),
                env=env_ok,
            )
            try:
                body = None
                for _ in range(30):
                    try:
                        body = json.loads(urllib.request.urlopen("http://127.0.0.1:8782/api/health", timeout=2).read())
                        break
                    except Exception:
                        time.sleep(0.3)
                self.assertIsNotNone(body)
                self.assertEqual(body["status"], "ok")
                self.assertEqual(body["engine"], "twinforge")
                self.assertEqual(len(body["models"]), 3)
                self.assertTrue(all(m["loaded"] for m in body["models"]))
            finally:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
