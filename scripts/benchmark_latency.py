"""Benchmark Engine.ingest and Engine.what_if latency against NFR targets."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.evaluate import check_latency_targets, measure_latency, save_json_report
from twinforge.simulate import generate_pump
from twinforge.utils import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark TwinForgeAI sync and what-if latency.")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "latency.log")
    eng = Engine()
    df, _ = generate_pump(hours=6, seed=10, fault="bearing_wear", onset_h=1, fail_h=5)
    rows = df.to_dict("records")

    # Warm buffer with initial samples before timing single-batch ingest & what-if.
    for i in range(0, 120, 15):
        eng.ingest(rows[i : i + 15])

    cursor = [120]

    def ingest_step() -> None:
        idx = cursor[0]
        if idx + 1 >= len(rows):
            eng.reset()
            for j in range(0, 120, 15):
                eng.ingest(rows[j : j + 15])
            idx = 120
        eng.ingest([rows[idx]])
        cursor[0] = idx + 1

    sync_stats = measure_latency(ingest_step, iterations=args.iterations, warmup=3, target_ms=1000.0)
    whatif_stats = measure_latency(
        eng.what_if,
        "bearing",
        iterations=args.iterations,
        warmup=5,
        target_ms=2000.0,
        load_factor=1.3,
    )

    report = {
        "sync_latency": sync_stats,
        "whatif_response": whatif_stats,
        "all_passed": bool(sync_stats["within_target"] and whatif_stats["within_target"]),
    }
    logger.info("Latency benchmark: %s", report)
    print("Latency benchmark:", report)

    if args.save:
        save_json_report(report, ROOT / "results" / "latency_benchmark.json")


if __name__ == "__main__":
    main()
