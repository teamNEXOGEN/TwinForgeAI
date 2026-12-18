"""Run full data generation and baseline training pipeline."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for script in ("generate_pump_data.py", "train_baseline.py"):
        script_path = ROOT / "scripts" / script
        print(f"Running {script}...")
        subprocess.run([sys.executable, str(script_path)], check=True, cwd=ROOT)
    print("train_all completed.")


if __name__ == "__main__":
    main()
