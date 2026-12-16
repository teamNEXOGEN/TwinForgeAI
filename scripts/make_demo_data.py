"""Generate lightweight CSV test fixtures and demo samples."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.simulate import generate_pump


def main() -> None:
    fixtures_dir = ROOT / "tests" / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    healthy, _ = generate_pump(hours=4, seed=1, fault=None)
    healthy.to_csv(fixtures_dir / "tiny_healthy.csv", index=False)

    degrad, _ = generate_pump(hours=8, seed=2, fault="bearing_wear", onset_h=2, fail_h=7)
    degrad.to_csv(fixtures_dir / "tiny_degradation.csv", index=False)

    print(
        f"Created fixtures: tiny_healthy.csv ({len(healthy)} rows), "
        f"tiny_degradation.csv ({len(degrad)} rows)"
    )


if __name__ == "__main__":
    main()
