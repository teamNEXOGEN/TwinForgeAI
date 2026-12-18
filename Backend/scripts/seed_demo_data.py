"""Pre-load the DB with a realistic history so the dashboard is not empty at the start of a demo.
Run with the server STOPPED: python scripts/seed_demo_data.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_settings  # noqa: E402
from app.services.simulated_engine import SimulatedEngine  # noqa: E402
from app.storage.db import Database  # noqa: E402
from app.storage.repository import Repository  # noqa: E402

s = load_settings()
db = Database(s.db_file); db.init_schema()
repo = Repository(db); repo.clear_states()
eng = SimulatedEngine(seed=s.seed, history_size=s.history_size, costs=s.costs.model_dump(), thresholds=s.thresholds.model_dump())
for _ in range(60):
    repo.add_state(eng.step())
repo.add_event("info", "Demo data seeded: 60 ticks of healthy operation")
print(f"seeded {repo.count_states()} states into {s.db_file}")
