"""Shared test helpers and optional pytest fixtures for TwinForgeAI tests."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

try:
    import pytest
except ImportError:  # pragma: no cover - allows unittest discovery without pytest
    pytest = None

from twinforge import Engine, load_profile
from twinforge.simulate import generate_pump


def make_engine(hours: float = 24.0, seed: int = 100) -> Engine:
    """Create a fresh centrifugal pump Engine trained on a quick healthy run."""
    healthy, _ = generate_pump(
        hours=hours,
        seed=seed,
        fault=None,
        load_mean=0.80,
        load_amp=0.45,
        ambient_mean=28.0,
        ambient_amp=12.0,
    )
    return Engine(profile=load_profile(), healthy=healthy)


if pytest is not None:

    @pytest.fixture(scope="module")
    def engine() -> Engine:
        return Engine()

    @pytest.fixture
    def fresh_engine() -> Engine:
        return make_engine()
