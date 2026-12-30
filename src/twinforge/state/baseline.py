"""Physics-informed Ridge regression baseline estimating expected healthy signals from context."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf
from sklearn.linear_model import Ridge, RidgeCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ..utils.model_io import safe_joblib_load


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
    """Build physics-informed operating-condition features for centrifugal pump estimation."""
    data: dict[str, Any] = {}
    load: pd.Series | None = None
    if "load" in df.columns:
        load = pd.to_numeric(df["load"], errors="coerce")
        load_pos = load.clip(lower=0.0)
        data["load"] = load
        data["load2"] = load ** 2
        data["load3"] = load ** 3
        data["load_pow13"] = load_pos ** 1.3
        data["load_hinge_07"] = (load - 0.7).clip(lower=0.0)
        data["load_hinge_09"] = (load - 0.9).clip(lower=0.0)

    amb_series: pd.Series | None = None
    if "ambient" in df.columns:
        amb_series = pd.to_numeric(df["ambient"], errors="coerce")
        data["ambient"] = amb_series
    elif "ambient_temp" in df.columns:
        amb_series = pd.to_numeric(df["ambient_temp"], errors="coerce")
        data["ambient_temp"] = amb_series

    if load is not None and amb_series is not None:
        data["load_x_ambient"] = load * amb_series

    if profile is not None:
        for col in profile.get("context", []):
            if col not in data and col in df.columns:
                data[col] = pd.to_numeric(df[col], errors="coerce")

    if not data:
        raise ValueError("Input DataFrame contains no operating context columns (load/ambient)")

    return pd.DataFrame(data, index=df.index)


class Baseline:
    """Per-signal regularized physics-informed regression model of normal behaviour."""

    def __init__(self, alpha: float = 1e-3, auto_tune: bool = True):
        self.alpha = float(alpha)
        self.auto_tune = bool(auto_tune)
        self.signals: list[str] = []
        self.feature_names: list[str] = []
        self.models: dict[str, Any] = {}
        self.sigma: dict[str, float] = {}
        self.precision_matrix: np.ndarray | None = None
        self.covariance_matrix: np.ndarray | None = None
        self.cov_signals: list[str] = []
        self.load_range: tuple[float, float] = (0.0, 1.5)
        self.ambient_range: tuple[float, float] = (0.0, 50.0)
        self._profile: dict[str, Any] | None = None

    def fit(
        self,
        healthy: pd.DataFrame,
        profile: Mapping[str, Any],
        validation_healthy: pd.DataFrame | None = None,
    ) -> Baseline:
        """Fit one regularized model per health signal and estimate residual sigma & covariance."""
        self._profile = dict(profile)
        self.signals = _health_signals(profile)
        self.models, self.sigma = {}, {}

        X = features(healthy, profile=profile)
        self.feature_names = list(X.columns)

        from sklearn.base import clone
        from sklearn.model_selection import KFold, cross_val_predict

        val_resids: dict[str, pd.Series] = {}
        alphas = tuple(sorted({self.alpha, 1e-4, 1e-3, 1e-2, 1e-1, 1.0, 5.0, 20.0}))
        adapt_alphas = (0.1, 1.0, 5.0, 20.0, 50.0)

        for sig in self.signals:
            if sig not in healthy.columns:
                continue
            target = pd.to_numeric(healthy[sig], errors="coerce")
            ok = X.notna().all(axis=1) & target.notna()
            if not ok.any():
                raise ValueError(f"No valid training rows available for signal '{sig}'")

            X_ok = X.loc[ok].to_numpy(dtype=float)
            y_ok = target.loc[ok].to_numpy(dtype=float)
            n_ok = int(ok.sum())
            cv = (
                KFold(n_splits=min(5, max(2, n_ok // 30)), shuffle=False)
                if (validation_healthy is None and self.auto_tune and n_ok >= 60)
                else None
            )

            if self.auto_tune and n_ok >= 20:
                reg = RidgeCV(
                    alphas=adapt_alphas if cv is not None else alphas,
                    cv=cv,
                )
            else:
                reg = Ridge(alpha=self.alpha)
            model = Pipeline([("scaler", StandardScaler()), ("reg", reg)]).fit(X_ok, y_ok)
            self.models[sig] = model

            if validation_healthy is not None and sig in validation_healthy.columns:
                Xv = features(validation_healthy, profile=profile)
                for col in self.feature_names:
                    if col not in Xv.columns:
                        Xv[col] = np.nan
                Xv = Xv[self.feature_names]
                yv = pd.to_numeric(validation_healthy[sig], errors="coerce")
                ok_v = Xv.notna().all(axis=1) & yv.notna()
                resid_arr = yv.loc[ok_v].to_numpy(dtype=float) - model.predict(
                    Xv.loc[ok_v].to_numpy(dtype=float)
                )
                resid = pd.Series(resid_arr, index=yv.loc[ok_v].index)
            elif cv is not None:
                # Use chronological out-of-fold residuals so single-window calibration sigma
                # reflects true out-of-block thermal lag and load-inference error.
                resid_arr = y_ok - cross_val_predict(clone(model), X_ok, y_ok, cv=cv)
                resid = pd.Series(resid_arr, index=target.loc[ok].index)
            else:
                resid_arr = y_ok - model.predict(X_ok)
                resid = pd.Series(resid_arr, index=target.loc[ok].index)

            val_resids[sig] = resid
            if len(resid) > 1:
                std_val = float(resid.std())
                mad_val = float(1.4826 * np.median(np.abs(resid.to_numpy() - np.median(resid.to_numpy()))))
                robust_std = 0.5 * std_val + 0.5 * mad_val if mad_val > 0 else std_val
            else:
                robust_std = 1e-6
            self.sigma[sig] = max(robust_std if not np.isnan(robust_std) else 1e-6, 1e-6)

        self.signals = list(self.models.keys())

        # Estimate regularized precision matrix across standardized healthy residuals
        if len(self.signals) >= 2 and val_resids:
            resid_df = pd.DataFrame(val_resids).dropna()
            if len(resid_df) >= max(20, len(self.signals) * 3):
                std_df = resid_df / pd.Series(self.sigma)
                lw = LedoitWolf(assume_centered=True).fit(std_df.to_numpy(dtype=float))
                self.covariance_matrix = np.asarray(lw.covariance_, dtype=float)
                self.precision_matrix = np.asarray(lw.precision_, dtype=float)
                self.cov_signals = list(std_df.columns)
            else:
                self.covariance_matrix = None
                self.precision_matrix = None
                self.cov_signals = []
        else:
            self.covariance_matrix = None
            self.precision_matrix = None
            self.cov_signals = []

        if "load" in healthy.columns and healthy["load"].notna().any():
            self.load_range = (
                float(healthy["load"].min()),
                float(healthy["load"].max()),
            )
        amb_col = "ambient_temp" if "ambient_temp" in healthy.columns else ("ambient" if "ambient" in healthy.columns else None)
        if amb_col is not None and healthy[amb_col].notna().any():
            self.ambient_range = (
                float(healthy[amb_col].min()),
                float(healthy[amb_col].max()),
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
        X_arr = X.to_numpy(dtype=float)
        ok_arr = ~np.isnan(X_arr).any(axis=1)
        n_rows = len(df)
        out_cols: dict[str, np.ndarray] = {}
        if ok_arr.all():
            for sig in self.signals:
                out_cols[sig] = np.asarray(self.models[sig].predict(X_arr), dtype=float)
        elif ok_arr.any():
            X_ok = X_arr[ok_arr]
            for sig in self.signals:
                arr = np.full(n_rows, np.nan, dtype=float)
                arr[ok_arr] = self.models[sig].predict(X_ok)
                out_cols[sig] = arr
        else:
            for sig in self.signals:
                out_cols[sig] = np.full(n_rows, np.nan, dtype=float)
        return pd.DataFrame(out_cols, index=df.index)

    def residuals(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute measured minus expected residuals for each health signal."""
        exp = self.expected(df)
        measured = pd.DataFrame(
            {sig: pd.to_numeric(df[sig], errors="coerce") if sig in df.columns else np.nan for sig in self.signals},
            index=df.index,
        )
        return measured - exp

    def save(self, model_dir: str | Path) -> dict[str, Path]:
        """Persist fitted models, metadata, covariance precision, and residual sigma to disk."""
        out_dir = Path(model_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        ridge_path = out_dir / "baseline_ridge.joblib"
        meta_path = out_dir / "baseline_meta.json"
        sigma_path = out_dir / "residual_sigma.json"

        joblib.dump(
            {
                "alpha": self.alpha,
                "auto_tune": self.auto_tune,
                "signals": self.signals,
                "feature_names": self.feature_names,
                "models": self.models,
                "precision_matrix": self.precision_matrix,
                "covariance_matrix": self.covariance_matrix,
                "cov_signals": self.cov_signals,
                "load_range": self.load_range,
                "ambient_range": self.ambient_range,
                "profile": self._profile,
            },
            ridge_path,
        )
        meta_path.write_text(
            json.dumps(
                {
                    "alpha": self.alpha,
                    "auto_tune": self.auto_tune,
                    "signals": self.signals,
                    "feature_names": self.feature_names,
                    "load_range": list(self.load_range),
                    "ambient_range": list(self.ambient_range),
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
        payload = safe_joblib_load(in_dir / "baseline_ridge.joblib")
        if not isinstance(payload, dict) or "models" not in payload:
            raise ValueError(f"Could not load compatible baseline_ridge.joblib from {in_dir}")
        sigma = json.loads((in_dir / "residual_sigma.json").read_text(encoding="utf-8"))

        obj = cls(
            alpha=float(payload["alpha"]),
            auto_tune=bool(payload.get("auto_tune", True)),
        )
        obj.signals = list(payload["signals"])
        obj.feature_names = list(payload["feature_names"])
        obj.models = dict(payload["models"])
        obj.precision_matrix = payload.get("precision_matrix")
        obj.covariance_matrix = payload.get("covariance_matrix")
        if obj.covariance_matrix is None and obj.precision_matrix is not None:
            try:
                obj.covariance_matrix = np.linalg.pinv(np.asarray(obj.precision_matrix, dtype=float))
            except np.linalg.LinAlgError:
                obj.covariance_matrix = None
        obj.cov_signals = list(payload.get("cov_signals", []))
        obj.load_range = tuple(payload["load_range"])
        obj.ambient_range = tuple(payload.get("ambient_range", (0.0, 50.0)))
        obj._profile = payload.get("profile")
        obj.sigma = {k: float(v) for k, v in sigma.items()}
        return obj

    def component_precision(self, signals: list[str]) -> np.ndarray | None:
        """Extract the marginal precision matrix Sigma_{S,S}^{-1} for `signals`."""
        if not signals or not self.cov_signals:
            return None
        if not all(s in self.cov_signals for s in signals):
            return None
        idxs = [self.cov_signals.index(s) for s in signals]
        cov = self.covariance_matrix
        if cov is None and self.precision_matrix is not None:
            cov = np.linalg.pinv(np.asarray(self.precision_matrix, dtype=float))
        if cov is None:
            return None
        sub_cov = np.asarray(cov, dtype=float)[np.ix_(idxs, idxs)]
        try:
            return np.linalg.inv(sub_cov + 1e-6 * np.eye(len(idxs)))
        except np.linalg.LinAlgError:
            return np.linalg.pinv(sub_cov)
