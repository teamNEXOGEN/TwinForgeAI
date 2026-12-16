"""Reconstruct historical pump failure and verify early warning lead time."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge import Engine
from twinforge.simulate import run_scenario
from twinforge.twin import replay_historical_failure
from twinforge.utils import configure_logging


def main() -> None:
    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "digital_twin_replay.log")
    df, truth = run_scenario("historical_failure_replay", hours=72, seed=501)
    eng = Engine()

    for i in range(0, len(df), 30):
        eng.ingest(df.iloc[i : i + 30].to_dict("records"))

    fail_idx = int(np.argmax(truth["failed"].to_numpy())) if truth["failed"].any() else len(df) - 1
    fail_ts = df["timestamp"].iloc[fail_idx].isoformat()
    audit = replay_historical_failure(
        eng.state_history.to_list(),
        component="bearing",
        failure_timestamp=fail_ts,
        required_lead_time_h=float(eng.profile["maintenance"]["lead_time_h"]),
    )
    logger.info("Digital twin replay audit: warned_earlier=%s lead_h=%s", audit["warned_earlier"], audit["warning_lead_time_h"])
    print(
        f"warned_earlier={audit['warned_earlier']}, "
        f"warning_lead_time_h={audit['warning_lead_time_h']}, "
        f"actionable={audit['actionable_before_lead_time']}"
    )


if __name__ == "__main__":
    main()
