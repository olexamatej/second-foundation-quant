"""Standard EPF baselines: Naive (d-1/d-7) and 24-hour rolling Ridge ARX (LEAR-style)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from src.core import DatasetSplit
from src.strategies.robust import causal_fill


class ZeroStrategy:
    """Zero-volume / do-nothing baseline (must beat forced activity on null scenarios)."""

    name = "zero"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return np.zeros(len(split.test_df), dtype=float)


class NaiveEPFStrategy:
    """Official Lago et al. naive benchmark: d-7 for Mon/Sat/Sun, d-1 for Tue-Fri."""

    name = "naive"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        split = causal_fill(split)
        p = int(split.rows_per_period)
        full = pd.concat([split.train_df, split.test_df], ignore_index=True)
        prices = full[split.target_col].to_numpy(dtype=float)
        dates = pd.to_datetime(full[split.time_col])

        n_train = len(split.train_df)
        n_test = len(split.test_df)
        preds = np.empty(n_test, dtype=float)

        for i in range(n_test):
            idx = n_train + i
            lag = 7 * p if dates.iloc[idx].dayofweek in (0, 5, 6) else p
            preds[i] = prices[idx - lag] if idx >= lag else prices[max(0, idx - p)]
        return preds


class LEARStrategy:
    """24-hour multi-output Ridge ARX baseline with optional arcsinh & rolling recalibration.

    Flags (1 mechanic = 1 flag):
      - `alpha`: L2 regularization strength
      - `cal_days`: trailing calibration window in days
      - `recal_every`: refit every N test days (0 = fit once on train_df)
      - `use_arcsinh`: variance-stabilizing arcsinh transform fit strictly on calibration window
      - `use_exo`: include day-ahead feature_cols from DatasetSplit
    """

    name = "lear"
    DEFAULTS: dict[str, Any] = {
        "alpha": 10.0,
        "cal_days": 365,
        "recal_every": 0,
        "use_arcsinh": False,
        "use_exo": True,
    }

    @staticmethod
    def _build_day_features(
        prices_2d: np.ndarray,
        exo_list: list[np.ndarray],
        dow: np.ndarray,
        day_idx: int,
    ) -> np.ndarray:
        feats: list[np.ndarray] = [
            prices_2d[day_idx - 1],
            prices_2d[day_idx - 2],
            prices_2d[day_idx - 3],
            prices_2d[day_idx - 7],
            np.array(
                [
                    prices_2d[day_idx - 1].mean(),
                    prices_2d[day_idx - 1].max(),
                    prices_2d[day_idx - 1].min(),
                ],
                dtype=float,
            ),
        ]
        for exo_2d in exo_list:
            feats.append(exo_2d[day_idx])
            feats.append(exo_2d[day_idx - 1])
        dow_oh = np.zeros(7, dtype=float)
        dow_oh[int(dow[day_idx])] = 1.0
        feats.append(dow_oh)
        return np.concatenate(feats)

    def _fit_and_predict_block(
        self,
        prices_raw: np.ndarray,
        exo_list: list[np.ndarray],
        dow: np.ndarray,
        train_end_day: int,
        pred_start_day: int,
        pred_end_day: int,
        *,
        alpha: float,
        cal_days: int,
        use_arcsinh: bool,
    ) -> np.ndarray:
        cal_start_day = max(7, train_end_day - cal_days)

        # Fit arcsinh scale strictly on the trailing calibration window [cal_start_day, train_end_day)
        if use_arcsinh:
            cal_slice = prices_raw[cal_start_day:train_end_day]
            med = float(np.median(cal_slice))
            mad = float(np.median(np.abs(cal_slice - med))) + 1e-6
            scale = 1.4826 * mad
            prices_t = np.arcsinh((prices_raw - med) / scale)
        else:
            med, scale = 0.0, 1.0
            prices_t = prices_raw

        X_tr = np.vstack(
            [
                self._build_day_features(prices_t, exo_list, dow, d)
                for d in range(cal_start_day, train_end_day)
            ]
        )
        Y_tr = prices_t[cal_start_day:train_end_day]

        X_te = np.vstack(
            [
                self._build_day_features(prices_t, exo_list, dow, d)
                for d in range(pred_start_day, pred_end_day)
            ]
        )

        mu = X_tr.mean(axis=0)
        sd = X_tr.std(axis=0) + 1e-8
        model = Ridge(alpha=alpha)
        model.fit((X_tr - mu) / sd, Y_tr)
        Y_hat = model.predict((X_te - mu) / sd)

        if use_arcsinh:
            Y_hat = np.sinh(Y_hat) * scale + med
        return Y_hat

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        alpha = float(params["alpha"])
        cal_days = int(params["cal_days"])
        recal_every = int(params["recal_every"])
        use_arcsinh = bool(params["use_arcsinh"])
        use_exo = bool(params["use_exo"])

        split = causal_fill(split)
        p = int(split.rows_per_period)
        full = pd.concat([split.train_df, split.test_df], ignore_index=True)
        n_test = len(split.test_df)
        n_train_days = len(split.train_df) // p
        n_test_days = -(-n_test // p)  # a partial last day still gets a prediction
        n_total_days = n_train_days + n_test_days
        n_rows = n_train_days * p + n_test

        def by_day(col: str) -> np.ndarray:
            arr = full[col].to_numpy(dtype=float)[:n_rows]
            return np.pad(arr, (0, n_total_days * p - n_rows), mode="edge").reshape(n_total_days, p)

        prices_raw = by_day(split.target_col)
        exo_list: list[np.ndarray] = []
        if use_exo:
            exo_list = [by_day(col) for col in split.feature_cols if col in full.columns]

        dates = pd.to_datetime(full[split.time_col].iloc[:n_rows:p])
        dow = dates.dt.dayofweek.to_numpy()

        step = n_test_days if recal_every <= 0 else recal_every
        blocks: list[np.ndarray] = []
        for offset in range(0, n_test_days, step):
            start_d = n_train_days + offset
            end_d = min(n_train_days + offset + step, n_total_days)
            # Strictly causal: model predicting [start_d, end_d) trains only on days < start_d
            blocks.append(
                self._fit_and_predict_block(
                    prices_raw,
                    exo_list,
                    dow,
                    train_end_day=start_d,
                    pred_start_day=start_d,
                    pred_end_day=end_d,
                    alpha=alpha,
                    cal_days=cal_days,
                    use_arcsinh=use_arcsinh,
                )
            )
        return np.vstack(blocks).reshape(-1)[:n_test]
