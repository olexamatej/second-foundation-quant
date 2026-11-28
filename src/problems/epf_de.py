"""EPFtoolbox electricity price forecasting & feasible battery arbitrage problem adapters.

Downloads official Lago et al. (Applied Energy 2021) CSVs directly from Zenodo
(no legacy `epftoolbox` PyPI dependency) and provides a deterministic synthetic mode
for offline testing.
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from src.core import (
    DatasetSplit,
    EvaluationOutput,
    SplitZone,
    compute_data_fingerprint,
    harness_home,
)

ZENODO_URLS = {
    "DE": "https://zenodo.org/record/4624805/files/DE.csv?download=1",
    "NP": "https://zenodo.org/record/4624805/files/NP.csv?download=1",
    "FR": "https://zenodo.org/record/4624805/files/FR.csv?download=1",
}


def _generate_synthetic_epf(n_days: int = 900, seed: int = 7) -> pd.DataFrame:
    """Realistic hourly electricity dataset with diurnal/weekly cycles, spikes, negatives & drift."""
    rng = np.random.default_rng(seed)
    n_hours = n_days * 24
    dates = pd.date_range("2020-01-01", periods=n_hours, freq="h")
    hours = dates.hour.to_numpy()
    dow = dates.dayofweek.to_numpy()
    day_idx = np.arange(n_hours) // 24

    diurnal_load = 45.0 + 12.0 * np.sin(2 * np.pi * (hours - 7) / 24.0) - 6.0 * (dow >= 5)
    seasonal = 6.0 * np.cos(2 * np.pi * day_idx / 365.0)
    exo_load = diurnal_load + seasonal + rng.normal(0, 2.2, n_hours)

    solar = np.maximum(0.0, np.sin(np.pi * (hours - 6) / 12.0)) * (
        1.0 + 0.4 * np.sin(2 * np.pi * day_idx / 365.0)
    )
    wind = np.clip(
        10.0 + 6.0 * np.sin(2 * np.pi * day_idx / 11.0) + rng.normal(0, 3.0, n_hours),
        0,
        30,
    )
    exo_ren = 14.0 * solar + wind

    drift = np.zeros(n_days)
    for d in range(1, n_days):
        drift[d] = 0.985 * drift[d - 1] + rng.normal(0, 0.9)
    drift_h = np.repeat(drift, 24)

    net_load = exo_load - 0.85 * exo_ren
    base_price = 18.0 + 0.95 * net_load + 0.015 * np.maximum(net_load - 35.0, 0.0) ** 2 + drift_h
    spikes = (rng.random(n_hours) < 0.012) * rng.exponential(45.0, n_hours)
    neg_dips = (exo_ren > 26.0) * rng.uniform(-35.0, -5.0, n_hours)
    price = base_price + spikes + neg_dips + rng.normal(0, 3.5, n_hours)

    return pd.DataFrame(
        {
            "Date": dates,
            "Price": np.round(price, 3),
            "Exogenous 1": np.round(exo_load, 3),
            "Exogenous 2": np.round(exo_ren, 3),
        }
    )


def _validate_hourly_grid(df: pd.DataFrame) -> pd.DataFrame:
    """Assert contiguous 1-hour timestamps starting at hour 0 and trim to whole days."""
    ts = pd.to_datetime(df["Date"])
    if ts.iloc[0].hour != 0:
        raise ValueError(f"Expected hourly series starting at hour 0, got {ts.iloc[0]}")
    diffs = ts.diff().iloc[1:]
    if not (diffs == pd.Timedelta(hours=1)).all():
        bad = diffs[diffs != pd.Timedelta(hours=1)]
        raise ValueError(
            f"Non-contiguous hourly timestamps detected ({len(bad)} gaps/duplicates, "
            f"first at index {bad.index[0]})."
        )
    n_days = len(df) // 24
    return df.iloc[: n_days * 24].reset_index(drop=True)


def load_epf_dataframe(
    market: str = "DE",
    *,
    synthetic: bool = False,
    data_dir: Path | None = None,
) -> pd.DataFrame:
    """Load EPF dataset from local cache or download from Zenodo."""
    if synthetic:
        return _validate_hourly_grid(_generate_synthetic_epf())

    cache_dir = data_dir or (harness_home() / "data")
    cache_dir.mkdir(parents=True, exist_ok=True)
    csv_path = cache_dir / f"{market}.csv"

    if not csv_path.exists():
        url = ZENODO_URLS[market]
        try:
            urllib.request.urlretrieve(url, csv_path)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to download {market}.csv from {url}. "
                f"Use `--problem epf_de_synth` for offline testing, or place {csv_path} manually."
            ) from exc

    df = pd.read_csv(csv_path)
    df.columns = ["Date", "Price", "Exogenous 1", "Exogenous 2"][: len(df.columns)]
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    return _validate_hourly_grid(df)


def _naive_predictions(split: DatasetSplit) -> np.ndarray:
    """Official Lago et al. naive forecast (d-7 Mon/Sat/Sun, d-1 Tue-Fri) for rMAE."""
    full = pd.concat([split.train_df, split.test_df], ignore_index=True)
    prices = full[split.target_col].to_numpy(dtype=float)
    dates = pd.to_datetime(full[split.time_col])
    n_train = len(split.train_df)
    n_test = len(split.test_df)
    out = np.empty(n_test, dtype=float)
    for i in range(n_test):
        idx = n_train + i
        lag = 168 if dates.iloc[idx].dayofweek in (0, 5, 6) else 24
        out[i] = prices[idx - lag] if idx >= lag else prices[max(0, idx - 24)]
    return out


def _best_feasible_cycle(prices_24: np.ndarray, k: int, eta: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Pick split hour t in [k, 24-k]: charge k cheapest hours < t, discharge k highest >= t."""
    best_profit = -np.inf
    best_chg = np.arange(k)
    best_dis = np.arange(24 - k, 24)
    for t in range(k, 24 - k + 1):
        chg_local = np.argsort(prices_24[:t])[:k]
        dis_local = t + np.argsort(prices_24[t:])[-k:]
        profit = float(eta * prices_24[dis_local].sum() - prices_24[chg_local].sum())
        if profit > best_profit:
            best_profit = profit
            best_chg = chg_local
            best_dis = dis_local
    return best_chg, best_dis, best_profit


class EPFDEProblem:
    """Day-ahead hourly electricity price forecasting (24h/day, scored by daily MAE + rMAE)."""

    metric_name = "daily_MAE"
    higher_is_better = False

    def __init__(self, market: str = "DE", synthetic: bool = False) -> None:
        self.market = market
        self.synthetic = synthetic
        suffix = "_synth" if synthetic else ""
        self.name = f"epf_{market.lower()}{suffix}"

    def _config_dict(self) -> dict[str, object]:
        return {"market": self.market, "synthetic": self.synthetic}

    def _split_bounds(self, n_days: int) -> tuple[int, int, int]:
        holdout_days = max(60, int(0.20 * n_days))
        select_days = max(60, int(0.15 * n_days))
        search_days = max(60, int(0.15 * n_days))
        s_end = n_days - holdout_days - select_days
        s_start = s_end - search_days
        sel_end = n_days - holdout_days
        return s_start, s_end, sel_end

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        """Return train+search data for discovery (select & holdout excluded by default)."""
        df = load_epf_dataframe(self.market, synthetic=self.synthetic)
        if allow_holdout:
            return df
        n_days = len(df) // 24
        _, s_end, _ = self._split_bounds(n_days)
        return df.iloc[: s_end * 24].copy()

    def load_split(self, zone: SplitZone) -> DatasetSplit:
        df = load_epf_dataframe(self.market, synthetic=self.synthetic)
        n_days = len(df) // 24
        s_start, s_end, sel_end = self._split_bounds(n_days)

        if zone == "search":
            train_df = df.iloc[: s_start * 24]
            test_df = df.iloc[s_start * 24 : s_end * 24]
        elif zone == "select":
            train_df = df.iloc[: s_end * 24]
            test_df = df.iloc[s_end * 24 : sel_end * 24]
        else:
            train_df = df.iloc[: sel_end * 24]
            test_df = df.iloc[sel_end * 24 :]

        return DatasetSplit(
            zone=zone,
            train_df=train_df.reset_index(drop=True),
            test_df=test_df.reset_index(drop=True),
            target_col="Price",
            time_col="Date",
            feature_cols=["Exogenous 1", "Exogenous 2"],
        )

    def _daily_view(
        self, split: DatasetSplit, y_pred: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, list[str], list[str], list[str], str]:
        """Shared daily reshape, train-fitted spike regimes, timestamps, and data fingerprint."""
        y_true = split.test_df[split.target_col].to_numpy(dtype=float)
        if y_pred.shape != y_true.shape:
            raise ValueError(f"Expected y_pred shape {y_true.shape}, got {y_pred.shape}")

        n_days = len(y_true) // 24
        yt = y_true[: n_days * 24].reshape(n_days, 24)
        yp = y_pred[: n_days * 24].reshape(n_days, 24)

        # Fit spike threshold strictly on train_df so regime definitions are causal & consistent
        tr_prices = split.train_df[split.target_col].to_numpy(dtype=float)
        tr_days = len(tr_prices) // 24
        tr_day_max = tr_prices[: tr_days * 24].reshape(tr_days, 24).max(axis=1)
        spike_thr = float(np.percentile(tr_day_max, 85))

        regimes = [
            "spike" if (yt[d].max() >= spike_thr or yt[d].min() < 0.0) else "calm"
            for d in range(n_days)
        ]
        dates = pd.to_datetime(split.test_df[split.time_col].iloc[: n_days * 24])
        period_ids = [str(dates.iloc[d * 24].date()) for d in range(n_days)]
        timestamps = [t.isoformat() for t in dates]
        fp = compute_data_fingerprint(
            self.name, split.zone, period_ids, y_true[: n_days * 24], self._config_dict()
        )
        return yt, yp, period_ids, timestamps, regimes, fp

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        yt, yp, period_ids, timestamps, regimes, fp = self._daily_view(split, y_pred)
        daily_mae = np.mean(np.abs(yt - yp), axis=1)
        daily_rmse = np.sqrt(np.mean((yt - yp) ** 2, axis=1))

        naive_pred = _naive_predictions(split)[: yt.size].reshape(yt.shape)
        naive_mae = float(np.mean(np.abs(yt - naive_pred)))
        rmae = float(np.mean(daily_mae) / max(naive_mae, 1e-6))

        return EvaluationOutput(
            metric_name=self.metric_name,
            higher_is_better=False,
            period_ids=period_ids,
            period_scores=daily_mae,
            data_fingerprint=fp,
            y_true=yt.reshape(-1),
            y_pred=yp.reshape(-1),
            timestamps=timestamps,
            regimes=regimes,
            extra_metrics={
                "rMAE": rmae,
                "RMSE": float(np.mean(daily_rmse)),
                "p95_abs_err": float(np.percentile(np.abs(yt - yp), 95)),
            },
        )


class EPFBatteryProblem(EPFDEProblem):
    """Level-4 trading game: physically feasible 24h battery arbitrage (charge before discharge)."""

    metric_name = "daily_PnL"
    higher_is_better = True

    def __init__(
        self,
        market: str = "DE",
        synthetic: bool = False,
        efficiency: float = 0.85,
        cycle_hours: int = 4,
    ) -> None:
        super().__init__(market=market, synthetic=synthetic)
        suffix = "_synth" if synthetic else ""
        self.name = f"epf_battery{suffix}"
        self.efficiency = efficiency
        self.cycle_hours = cycle_hours

    def _config_dict(self) -> dict[str, object]:
        return {
            **super()._config_dict(),
            "efficiency": self.efficiency,
            "cycle_hours": self.cycle_hours,
        }

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        yt, yp, period_ids, timestamps, regimes, fp = self._daily_view(split, y_pred)
        n_days = len(yt)
        k = self.cycle_hours
        eta = self.efficiency

        daily_pnl = np.zeros(n_days, dtype=float)
        oracle_pnl = np.zeros(n_days, dtype=float)

        for d in range(n_days):
            chg_idx, dis_idx, exp_profit = _best_feasible_cycle(yp[d], k, eta)
            if exp_profit > 0.0:
                daily_pnl[d] = float(eta * yt[d, dis_idx].sum() - yt[d, chg_idx].sum())

            _, _, o_prof = _best_feasible_cycle(yt[d], k, eta)
            oracle_pnl[d] = max(0.0, o_prof)

        capture = float(daily_pnl.sum() / max(oracle_pnl.sum(), 1e-6))
        return EvaluationOutput(
            metric_name=self.metric_name,
            higher_is_better=True,
            period_ids=period_ids,
            period_scores=daily_pnl,
            data_fingerprint=fp,
            y_true=yt.reshape(-1),
            y_pred=yp.reshape(-1),
            timestamps=timestamps,
            regimes=regimes,
            extra_metrics={
                "oracle_capture": capture,
                "daily_MAE": float(np.mean(np.abs(yt - yp))),
            },
        )
