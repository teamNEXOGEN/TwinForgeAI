"""Ridge regression baseline estimating expected healthy signals from operating context."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge


def _health_signals(profile: Mapping[str, Any]) -> list[str]:
    try:
        from ..profile import health_signals as profile_health_signals  # type: ignore

        return profile_health_signals(profile)
    except (ImportError, AttributeError):
        context = set(profile.get("context", []))
        return [s for s in profile["signals"] if s not in context]


def features(
    df: pd.DataFrame,
    profile: Mapping[str, Any] | None = None,
) -> pd.DataFrame:
    """Build operating-condition regression features (load, load^2, ambient, extra context)."""
    data: dict[str, Any] = {}
    if "load" in df.columns:
        load = pd.to_numeric(df["load"], errors="coerce")
        data["load"] = load
        data["load2"] = load ** 2

    if "ambient" in df.columns:
        data["ambient"] = pd.to_numeric(df["ambient"], errors="coerce")
    elif "ambient_temp" in df.columns:
        data["ambient_temp"] = pd.to_numeric(df["ambient_temp"], errors="coerce")

    if profile is not None:
        for col in profile.get("context", []):
            if col not in data and col in df.columns:
                data[col] = pd.to_numeric(df[col], errors="coerce")

    if not data:
        raise ValueError("Input DataFrame contains no operating context columns (load/ambient)")

    return pd.DataFrame(data, index=df.index)


class Baseline:
    """Per-signal Ridge regression model of expected normal behaviour."""

    def __init__(self, alpha: float = 1e-3):
        self.alpha = float(alpha)
        self.signals: list[str] = []
        self.feature_names: list[str] = []
        self.models: dict[str, Ridge] = {}
        self.sigma: dict[str, float] = {}
        self.load_range: tuple[float, float] = (0.0, 1.5)
        self._profile: dict[str, Any] | None = None

    def fit(
        self,
        healthy: pd.DataFrame,
        profile: Mapping[str, Any],
        validation_healthy: pd.DataFrame | None = None,
    ) -> Baseline:
        """Fit one Ridge model per health signal on healthy data and estimate residual sigma."""
        self._profile = dict(profile)
        self.signals = _health_signals(profile)
        self.models, self.sigma = {}, {}

        X = features(healthy, profile=profile)
        self.feature_names = list(X.columns)

        for sig in self.signals:
            if sig not in healthy.columns:
                continue
            target = pd.to_numeric(healthy[sig], errors="coerce")
            ok = X.notna().all(axis=1) & target.notna()
            if not ok.any():
                raise ValueError(f"No valid training rows available for signal '{sig}'")
            model = Ridge(alpha=self.alpha).fit(X.loc[ok], target.loc[ok])
            self.models[sig] = model

            if validation_healthy is not None and sig in validation_healthy.columns:
                Xv = features(validation_healthy, profile=profile)[self.feature_names]
                yv = pd.to_numeric(validation_healthy[sig], errors="coerce")
                ok_v = Xv.notna().all(axis=1) & yv.notna()
                resid = yv.loc[ok_v] - model.predict(Xv.loc[ok_v])
            else:
                resid = target.loc[ok] - model.predict(X.loc[ok])

            std_val = float(resid.std()) if len(resid) > 1 else 1e-6
            self.sigma[sig] = max(std_val if not np.isnan(std_val) else 1e-6, 1e-6)

        self.signals = list(self.models.keys())
        if "load" in healthy.columns and healthy["load"].notna().any():
            self.load_range = (
                float(healthy["load"].min()),
                float(healthy["load"].max()),
            )
        return self

    def expected(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict expected values for each modelled health signal where inputs are valid."""
        X = features(df, profile=self._profile)
        for col in self.feature_names:
            if col not in X.columns:
                if col == "ambient" and "ambient_temp" in X.columns:
                    X["ambient"] = X["ambient_temp"]
                elif col == "ambient_temp" and "ambient" in X.columns:
                    X["ambient_temp"] = X["ambient"]
                else:
                    X[col] = np.nan
        X = X[self.feature_names]
        ok = X.notna().all(axis=1)
        out = pd.DataFrame(np.nan, index=df.index, columns=self.signals)
        if ok.any():
            for sig in self.signals:
                out.loc[ok, sig] = self.models[sig].predict(X.loc[ok])
        return out

    def residuals(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute measured minus expected residuals for each health signal."""
        exp = self.expected(df)
        measured = pd.DataFrame(
            {sig: pd.to_numeric(df[sig], errors="coerce") if sig in df.columns else np.nan for sig in self.signals},
            index=df.index,
        )
        return measured - exp

    def save(self, model_dir: str | Path) -> dict[str, Path]:
        """Persist fitted Ridge models, metadata, and residual sigma to disk."""
        out_dir = Path(model_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        ridge_path = out_dir / "baseline_ridge.joblib"
        meta_path = out_dir / "baseline_meta.json"
        sigma_path = out_dir / "residual_sigma.json"

        joblib.dump(
            {
                "alpha": self.alpha,
                "signals": self.signals,
                "feature_names": self.feature_names,
                "models": self.models,
                "load_range": self.load_range,
                "profile": self._profile,
            },
            ridge_path,
        )
        meta_path.write_text(
            json.dumps(
                {
                    "alpha": self.alpha,
                    "signals": self.signals,
                    "feature_names": self.feature_names,
                    "load_range": list(self.load_range),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        sigma_path.write_text(json.dumps(self.sigma, indent=2), encoding="utf-8")
        return {"model": ridge_path, "meta": meta_path, "sigma": sigma_path}

    @classmethod
    def load(cls, model_dir: str | Path) -> Baseline:
        """Reload a persisted Baseline from `model_dir`."""
        in_dir = Path(model_dir)
        payload = joblib.load(in_dir / "baseline_ridge.joblib")
        sigma = json.loads((in_dir / "residual_sigma.json").read_text(encoding="utf-8"))

        obj = cls(alpha=float(payload["alpha"]))
        obj.signals = list(payload["signals"])
        obj.feature_names = list(payload["feature_names"])
        obj.models = dict(payload["models"])
        obj.load_range = tuple(payload["load_range"])
        obj._profile = payload.get("profile")
        obj.sigma = {k: float(v) for k, v in sigma.items()}
        return obj
