"""Version-resilient joblib loading for persisted scikit-learn artifacts."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any
import warnings

import joblib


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
