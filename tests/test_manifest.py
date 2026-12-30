"""Tests for models/manifest.json generation, environment version verification, recovery, and determinism."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "Backend" / "backend") not in sys.path:
    sys.path.append(str(ROOT / "Backend" / "backend"))

from twinforge.utils.model_io import (
    CORE_ARTIFACTS,
    ModelCompatibilityError,
    current_library_versions,
    load_manifest,
    safe_joblib_load,
    verify_manifest,
    verify_or_recover_models,
)


class TestModelManifest(unittest.TestCase):
    def test_manifest_present_and_verifies_in_current_env(self) -> None:
        models_dir = ROOT / "models"
        manifest = load_manifest(models_dir)
        self.assertIsNotNone(manifest, "models/manifest.json must exist")
        assert manifest is not None

        for key in ("schema_version", "generated_at_utc", "seed", "library_versions", "training_data", "metrics", "files"):
            self.assertIn(key, manifest)
        self.assertEqual(set(CORE_ARTIFACTS), set(manifest["files"].keys()))
        self.assertIn("scikit-learn", manifest["library_versions"])
        self.assertIn("numpy", manifest["library_versions"])
        self.assertEqual(len(manifest["training_data"]["hash"]), 64)

        res = verify_manifest(models_dir)
        self.assertTrue(res["ok"], f"Manifest verification failed: {res['errors']}")

    def test_sklearn_version_mismatch_fails_clearly_and_recovers(self) -> None:
        models_dir = ROOT / "models"
        versions = current_library_versions()
        bad_env = {**versions, "scikit-learn": "9.9.9"}

        res = verify_manifest(models_dir, env_versions=bad_env)
        self.assertFalse(res["ok"])
        self.assertEqual(res["mismatches"][0]["library"], "scikit-learn")
        msg = " ".join(res["errors"])
        self.assertIn("scikit-learn", msg)
        self.assertIn("9.9.9", msg)
        self.assertIn("train_all.py", msg)

        with self.assertRaises(ModelCompatibilityError) as ctx:
            verify_or_recover_models(models_dir, on_mismatch="error", env_versions=bad_env)
        self.assertIn("train_all.py", str(ctx.exception))

        # Auto-retrain recovery path
        with TemporaryDirectory() as tmp:
            mcopy = Path(tmp) / "models"
            shutil.copytree(models_dir, mcopy)
            mpath = mcopy / "manifest.json"
            mdata = json.loads(mpath.read_text(encoding="utf-8"))
            mdata["library_versions"]["scikit-learn"] = "1.4.0"
            mpath.write_text(json.dumps(mdata, indent=2), encoding="utf-8")

            retrained_called = []

            def fake_retrain(target_dir: Path) -> None:
                retrained_called.append(target_dir)
                subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts" / "train_all.py"),
                        "--skip-data",
                        "--seed",
                        "100",
                        "--models-dir",
                        str(target_dir),
                    ],
                    check=True,
                    cwd=ROOT,
                )

            rec = verify_or_recover_models(mcopy, on_mismatch="retrain", retrain_fn=fake_retrain)
            self.assertTrue(rec["ok"])
            self.assertEqual(len(retrained_called), 1)
            self.assertEqual(
                load_manifest(mcopy)["library_versions"]["scikit-learn"],
                versions["scikit-learn"],
            )

    def test_backend_startup_rejects_sklearn_version_mismatch_unless_degraded(self) -> None:
        from app.config import Settings  # type: ignore
        from app.main import create_app  # type: ignore

        with TemporaryDirectory() as tmp:
            mcopy = Path(tmp) / "models"
            shutil.copytree(ROOT / "models", mcopy)
            mpath = mcopy / "manifest.json"
            mdata = json.loads(mpath.read_text(encoding="utf-8"))
            mdata["library_versions"]["scikit-learn"] = "1.3.2"
            mpath.write_text(json.dumps(mdata, indent=2), encoding="utf-8")

            settings = Settings(db_path=":memory:", autostart=False, models_dir=str(mcopy))

            async def _boot():
                app = create_app(settings)
                async with app.router.lifespan_context(app):
                    return app.state.engine.health_report()

            with patch.dict(os.environ, {"ALLOW_DEGRADED": "", "TWINFORGE_AUTO_RETRAIN": ""}, clear=False):
                with self.assertRaises(RuntimeError) as ctx:
                    asyncio.run(_boot())
                self.assertIn("Library version mismatch for scikit-learn", str(ctx.exception))
                self.assertIn("train_all.py", str(ctx.exception))

            with patch.dict(os.environ, {"ALLOW_DEGRADED": "1", "TWINFORGE_AUTO_RETRAIN": ""}, clear=False):
                report = asyncio.run(_boot())
                self.assertTrue(report["degraded"])
                self.assertTrue(any("scikit-learn" in e for e in report["errors"]))

    def test_cli_verify_command_and_safe_joblib_load_kept(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "twinforge.utils.model_io", "--verify", str(ROOT / "models")],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Manifest OK", proc.stdout)

        with TemporaryDirectory() as tmp:
            bad_pkl = Path(tmp) / "bad.joblib"
            bad_pkl.write_bytes(b"corrupted")
            with self.assertWarns(RuntimeWarning):
                self.assertIsNone(safe_joblib_load(bad_pkl))

    def test_deterministic_retraining_given_seed(self) -> None:
        with TemporaryDirectory() as t1, TemporaryDirectory() as t2:
            d1, d2 = Path(t1), Path(t2)
            for out_dir in (d1, d2):
                subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts" / "train_baseline.py"),
                        "--seed",
                        "100",
                        "--hours",
                        "24",
                        "--models-dir",
                        str(out_dir),
                    ],
                    check=True,
                    cwd=ROOT,
                )
            m1 = load_manifest(d1)
            m2 = load_manifest(d2)
            assert m1 is not None and m2 is not None
            self.assertEqual(m1["training_data"], m2["training_data"])
            self.assertEqual(m1["metrics"], m2["metrics"])
            self.assertEqual(m1["seed"], m2["seed"])


if __name__ == "__main__":
    unittest.main()
