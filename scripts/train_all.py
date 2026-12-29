"""Run deterministic data generation, model training, and manifest generation/verification."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.utils.model_io import verify_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full TwinForgeAI data + training pipeline and write models/manifest.json.")
    parser.add_argument("--seed", type=int, default=100, help="Deterministic global training seed (default: 100)")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models", help="Output models directory")
    parser.add_argument("--skip-data", action="store_true", help="Skip generating synthetic/replay CSV datasets")
    args = parser.parse_args()

    if not args.skip_data:
        gen_path = ROOT / "scripts" / "generate_pump_data.py"
        print("Running generate_pump_data.py...")
        subprocess.run([sys.executable, str(gen_path)], check=True, cwd=ROOT)

    train_path = ROOT / "scripts" / "train_baseline.py"
    print(f"Running train_baseline.py (seed={args.seed})...")
    subprocess.run(
        [
            sys.executable,
            str(train_path),
            "--seed",
            str(args.seed),
            "--models-dir",
            str(args.models_dir),
        ],
        check=True,
        cwd=ROOT,
    )

    report = verify_manifest(args.models_dir)
    if not report["ok"]:
        raise RuntimeError(f"Post-training manifest verification failed: {'; '.join(report['errors'])}")
    print(f"train_all completed; verified manifest at {args.models_dir / 'manifest.json'}.")


if __name__ == "__main__":
    main()
