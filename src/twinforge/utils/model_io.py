"""Version-resilient model persistence, manifest creation, and environment verification."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from typing import Any
import warnings

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
import yaml

MANIFEST_FILENAME = "manifest.json"
RECOVERY_COMMAND = "python scripts/train_all.py --skip-data"

CORE_ARTIFACTS: tuple[str, ...] = (
    "baseline_ridge.joblib",
    "fault_classifier.joblib",
    "rul_forecaster.joblib",
    "baseline_meta.json",
    "residual_sigma.json",
    "forecast_params.json",
    "training_report.json",
)


class ModelCompatibilityError(RuntimeError):
    """Raised when model artifacts or environment library versions fail manifest verification."""


def safe_joblib_load(path: str | Path) -> Any | None:
    """Load a joblib artifact with Cython `_loss` aliasing and graceful fallback.

    Returns ``None`` if ``path`` does not exist or cannot be unpickled under the
    installed scikit-learn version so callers can fall back cleanly.
    """
    target = Path(path)
    if not target.exists():
        return None

    added_loss_alias = False
    if "_loss" not in sys.modules:
        try:
            from sklearn._loss import _loss as sklearn_cy_loss  # type: ignore

            sys.modules["_loss"] = sklearn_cy_loss
            added_loss_alias = True
        except Exception:
            pass

    try:
        return joblib.load(target)
    except (
        ModuleNotFoundError,
        ImportError,
        AttributeError,
        ValueError,
        TypeError,
        KeyError,
        EOFError,
        OSError,
    ) as exc:
        warnings.warn(
            f"Could not load {target.name} ({type(exc).__name__}: {exc}); using fallback.",
            RuntimeWarning,
            stacklevel=2,
        )
        return None
    finally:
        if added_loss_alias:
            sys.modules.pop("_loss", None)


def current_library_versions() -> dict[str, str]:
    """Return exact runtime library versions for manifest recording & startup checks."""
    return {
        "python": platform.python_version(),
        "scikit-learn": str(sklearn.__version__),
        "numpy": str(np.__version__),
        "scipy": str(scipy.__version__),
        "pandas": str(pd.__version__),
        "joblib": str(joblib.__version__),
        "pyyaml": str(yaml.__version__),
    }


def sha256_file(path: str | Path) -> str:
    """Compute hex SHA-256 checksum for a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_dataframe(df: pd.DataFrame) -> str:
    """Compute deterministic SHA-256 over a DataFrame's column names and row values."""
    h = hashlib.sha256()
    h.update("|".join(str(c) for c in df.columns).encode("utf-8"))
    row_hashes = pd.util.hash_pandas_object(df, index=False).to_numpy(dtype="uint64")
    h.update(row_hashes.tobytes())
    return h.hexdigest()


def build_manifest(
    models_dir: str | Path,
    *,
    seed: int | Mapping[str, Any],
    training_data: Mapping[str, Any],
    metrics: Mapping[str, Any],
    artifacts: Sequence[str] = CORE_ARTIFACTS,
    asset_id: str = "centrifugal_pump_01",
    generated_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build a model artifact manifest capturing versions, data hash, seed, metrics, and SHA-256s."""
    mdir = Path(models_dir)
    files_meta: dict[str, dict[str, Any]] = {}
    for fname in artifacts:
        fpath = mdir / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"Expected model artifact missing while building manifest: {fpath}")
        files_meta[fname] = {
            "sha256": sha256_file(fpath),
            "size_bytes": int(fpath.stat().st_size),
            "format": fpath.suffix.lstrip(".") or "binary",
        }

    seed_info = {"global": int(seed)} if isinstance(seed, int) else dict(seed)
    return {
        "schema_version": "1.0",
        "asset_id": asset_id,
        "generated_at_utc": generated_at_utc or datetime.now(timezone.utc).isoformat(),
        "seed": seed_info,
        "library_versions": current_library_versions(),
        "serialization": {
            "primary_format": "joblib",
            "loader": "twinforge.utils.model_io.safe_joblib_load",
            "skops_onnx_note": (
                "skops and skl2onnx are optional/uninstalled and RULForecaster bundles custom CQR dictionaries + "
                "isotonic/logistic calibrators alongside multi-quantile GBR estimators; mitigated via pinned "
                "requirements.lock, SHA-256 + version manifest checks, safe_joblib_load, and deterministic auto-retrain."
            ),
        },
        "training_data": dict(training_data),
        "metrics": dict(metrics),
        "recovery_command": RECOVERY_COMMAND,
        "files": files_meta,
    }


def write_manifest(models_dir: str | Path, **kwargs: Any) -> Path:
    """Create and write `models/manifest.json`, returning its path."""
    mdir = Path(models_dir)
    mdir.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest(mdir, **kwargs)
    out = mdir / MANIFEST_FILENAME
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return out


def load_manifest(models_dir: str | Path) -> dict[str, Any] | None:
    """Load `models/manifest.json` if present and valid JSON, else None."""
    path = Path(models_dir) / MANIFEST_FILENAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def verify_manifest(
    models_dir: str | Path,
    *,
    check_hashes: bool = True,
    checked_libraries: tuple[str, ...] = ("scikit-learn", "numpy", "joblib"),
    env_versions: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Verify `manifest.json` library versions and file SHA-256 digests against disk/runtime."""
    mdir = Path(models_dir)
    mpath = mdir / MANIFEST_FILENAME
    actual_versions = dict(env_versions) if env_versions is not None else current_library_versions()
    errors: list[str] = []
    mismatches: list[dict[str, str]] = []
    missing_files: list[str] = []
    hash_mismatches: list[str] = []

    if not mpath.is_file():
        errors.append(
            f"Model manifest missing: {mpath}. Recovery: run '{RECOVERY_COMMAND}' to train models and write manifest.json."
        )
        return {
            "ok": False,
            "manifest_present": False,
            "mismatches": mismatches,
            "missing_files": missing_files,
            "hash_mismatches": hash_mismatches,
            "errors": errors,
            "recovery_command": RECOVERY_COMMAND,
            "env_versions": actual_versions,
            "manifest": None,
        }

    manifest = load_manifest(mdir)
    if manifest is None:
        errors.append(
            f"Corrupted or unreadable manifest: {mpath}. Recovery: run '{RECOVERY_COMMAND}' to regenerate models and manifest.json."
        )
        return {
            "ok": False,
            "manifest_present": True,
            "mismatches": mismatches,
            "missing_files": missing_files,
            "hash_mismatches": hash_mismatches,
            "errors": errors,
            "recovery_command": RECOVERY_COMMAND,
            "env_versions": actual_versions,
            "manifest": None,
        }

    recorded_versions = manifest.get("library_versions") or {}
    for lib in checked_libraries:
        exp_v = recorded_versions.get(lib)
        act_v = actual_versions.get(lib)
        if exp_v and act_v and str(exp_v) != str(act_v):
            mismatches.append({"library": lib, "expected": str(exp_v), "actual": str(act_v)})
            errors.append(
                f"Library version mismatch for {lib}: manifest expects {exp_v}, environment has {act_v}. "
                f"Recovery: run '{RECOVERY_COMMAND}' (or set TWINFORGE_AUTO_RETRAIN=1) to rebuild compatible models."
            )

    files_section = manifest.get("files") or {}
    if check_hashes and isinstance(files_section, dict):
        for fname, meta in files_section.items():
            fpath = mdir / str(fname)
            if not fpath.is_file():
                missing_files.append(str(fname))
                errors.append(f"Manifest artifact missing: {fpath}")
                continue
            exp_sha = meta.get("sha256") if isinstance(meta, dict) else None
            if exp_sha and sha256_file(fpath) != str(exp_sha):
                hash_mismatches.append(str(fname))
                errors.append(
                    f"SHA-256 mismatch for {fpath.name}. Recovery: run '{RECOVERY_COMMAND}' to regenerate clean artifacts."
                )

    return {
        "ok": len(errors) == 0,
        "manifest_present": True,
        "mismatches": mismatches,
        "missing_files": missing_files,
        "hash_mismatches": hash_mismatches,
        "errors": errors,
        "recovery_command": RECOVERY_COMMAND,
        "env_versions": actual_versions,
        "manifest": manifest,
    }


def _default_retrain(models_dir: Path) -> None:
    here = Path(__file__).resolve()
    repo_root = next((p for p in here.parents if (p / "scripts" / "train_all.py").is_file()), here.parents[min(3, len(here.parents) - 1)])
    script_path = repo_root / "scripts" / "train_all.py"
    if not script_path.is_file():
        raise ModelCompatibilityError(
            f"Cannot auto-retrain: {script_path} not found. Run '{RECOVERY_COMMAND}' manually."
        )
    subprocess.run(
        [sys.executable, str(script_path), "--skip-data", "--models-dir", str(models_dir)],
        check=True,
        cwd=repo_root,
    )


def verify_or_recover_models(
    models_dir: str | Path,
    *,
    on_mismatch: str = "error",
    checked_libraries: tuple[str, ...] = ("scikit-learn", "numpy", "joblib"),
    env_versions: Mapping[str, str] | None = None,
    retrain_fn: Callable[[Path], None] | None = None,
) -> dict[str, Any]:
    """Compare runtime versions/checksums against `manifest.json` and recover or fail clearly."""
    mdir = Path(models_dir)
    report = verify_manifest(
        mdir,
        check_hashes=True,
        checked_libraries=checked_libraries,
        env_versions=env_versions,
    )
    if report["ok"]:
        return report

    if on_mismatch == "retrain":
        runner = retrain_fn or _default_retrain
        runner(mdir)
        report = verify_manifest(
            mdir,
            check_hashes=True,
            checked_libraries=checked_libraries,
            env_versions=env_versions,
        )
        if report["ok"]:
            report["retrained"] = True
            return report

    summary = "; ".join(report["errors"])
    if on_mismatch == "warn":
        warnings.warn(summary, RuntimeWarning, stacklevel=2)
        return report

    raise ModelCompatibilityError(summary)


def _cli() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Verify TwinForgeAI model manifest and environment versions.")
    parser.add_argument("--verify", type=Path, default=Path("models"), help="Models directory containing manifest.json")
    parser.add_argument("--skip-hashes", action="store_true", help="Check library versions only, skipping SHA-256 checks")
    args = parser.parse_args()

    res = verify_manifest(args.verify, check_hashes=not args.skip_hashes)
    if res["ok"]:
        m = res["manifest"]
        libs = m.get("library_versions", {})
        print(
            f"Manifest OK ({args.verify / MANIFEST_FILENAME}): "
            f"scikit-learn={libs.get('scikit-learn')} numpy={libs.get('numpy')} "
            f"files={len(m.get('files', {}))} seed={m.get('seed', {}).get('global')}"
        )
        return 0
    for err in res["errors"]:
        print(f"ERROR: {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    if "--verify" in sys.argv:
        raise SystemExit(_cli())
    if os.environ.get("CI") or len(sys.argv) == 1:
        raise SystemExit(_cli())
