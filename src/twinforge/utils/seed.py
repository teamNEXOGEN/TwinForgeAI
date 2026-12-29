"""Deterministic seeding helpers for reproducible runs and tests."""

from __future__ import annotations

import os
import random

import numpy as np


def set_global_seed(seed: int = 0) -> int:
    """Seed Python random, NumPy legacy RNG, and PYTHONHASHSEED consistently."""
    int_seed = int(seed)
    os.environ["PYTHONHASHSEED"] = str(int_seed)
    random.seed(int_seed)
    np.random.seed(int_seed)
    return int_seed


def make_rng(seed: int = 0) -> np.random.Generator:
    """Return an isolated NumPy Generator initialized from `seed`."""
    return np.random.default_rng(int(seed))
