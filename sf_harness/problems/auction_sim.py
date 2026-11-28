"""Synthetic auction practice problem with a hand-computed `selfcheck` of its scorer."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import (
    DatasetSplit,
    EvaluationOutput,
    SplitZone,
    compute_data_fingerprint,
)


class AuctionSimProblem:
    """Synthetic sealed-bid day-ahead vs intraday auction problem scored by daily ledger PnL.

    Strategy outputs a bid price `b` for each hour (or 0.0 / <= -1e6 to abstain).
    If `b > 0` and `clearing_C <= b`, strategy buys 1 MWh at `C` (uniform) and settles at intraday `V`
    minus `fee`. Includes null-edge regime days where abstaining (`zero` baseline) beats forced bids.
    """

    name = "auction_sim"
    metric_name = "daily_PnL"
    higher_is_better = True

    def __init__(self, fee_eur_mwh: float = 1.0, n_days: int = 360, seed: int = 19) -> None:
        self.fee = fee_eur_mwh
        self.n_days = n_days
        self.seed = seed

    def selfcheck(self) -> list[tuple[str, bool, str]]:
        """Known answers for `score()`, computed by hand on one 24 h day (C = 50 every hour, fee = 1).

        h0 V=60 bid 55 -> fills at C, +9 · h1 V=60 bid 49 < C -> no fill, missed +9
        h2 V=45 bid 50 = C -> fills, -6 · rest V=50 bid 0 -> abstain (net -1 each, oracle skips)
        """
        v = np.full(24, 50.0)
        v[:2], v[2] = 60.0, 45.0
        bids = np.zeros(24)
        bids[:3] = [55.0, 49.0, 50.0]
        test = pd.DataFrame(
            {
                "Date": pd.date_range("2025-01-01", periods=25, freq="h")[:24],
                "Price": v,
                "Clearing": 50.0,
                "Signal": 0.0,
                "IsNull": 0,
            }
        )
        split = DatasetSplit("dev", test.iloc[:0], test, "Price", "Date", ["Signal"])
        x = AuctionSimProblem(fee_eur_mwh=1.0).score(split, bids).extra_metrics
        part = AuctionSimProblem(fee_eur_mwh=1.0).score(
            DatasetSplit("dev", test.iloc[:0], pd.concat([test, test.iloc[:5]]), "Price", "Date", ["Signal"]),
            np.r_[bids, np.full(5, 55.0)],
        )
        checks = [
            ("fill iff 0 < C <= bid, pay C, settle V - fee", x["total_PnL"] == 3.0, f"PnL={x['total_PnL']} (want 3)"),
            ("oracle_PnL = sum of positive net edges", x["oracle_PnL"] == 18.0, f"oracle={x['oracle_PnL']} (want 18)"),
            ("capture = PnL / oracle_PnL", abs(x["capture"] - 3 / 18) < 1e-12, f"capture={x['capture']:.4f}"),
            ("missed_edge = unfilled positive edge", x["missed_edge"] == 9.0, f"missed={x['missed_edge']} (want 9)"),
            ("partial last day is dropped", len(part.period_scores) == 1, f"periods={len(part.period_scores)}"),
        ]
        return checks

    def _build_df(self) -> pd.DataFrame:
        rng = np.random.default_rng(self.seed)
        n_hours = self.n_days * 24
        dates = pd.date_range("2025-01-01", periods=n_hours, freq="h")
        day_idx = np.arange(n_hours) // 24
        # Signal feature: positive on signal days, zero-edge on null days (every 3rd day)
        is_null = (day_idx % 3) == 0
        sig = np.where(is_null, rng.normal(0, 1.0, n_hours), rng.normal(0, 8.0, n_hours))
        c_price = 50.0 + 10.0 * np.sin(2 * np.pi * dates.hour.to_numpy() / 24.0) + rng.normal(0, 6.0, n_hours)
        # Joint (C, V): V-C shrinks as C rises (fills at low C are favorable); edge when sig > 0 on non-null days
        edge = np.where(is_null, 0.0, 0.8 * sig)
        v_price = c_price + edge - 0.15 * (c_price - 50.0) + rng.normal(0, 5.0, n_hours)
        return pd.DataFrame(
            {
                "Date": dates,
                "Price": np.round(v_price, 3),
                "Clearing": np.round(c_price, 3),
                "Signal": np.round(sig, 3),
                "IsNull": is_null.astype(int),
            }
        )

    def _bounds(self) -> tuple[int, int, int]:
        h = int(0.20 * self.n_days)
        sel = int(0.20 * self.n_days)
        srch = int(0.20 * self.n_days)
        s_end = self.n_days - h - sel
        return s_end - srch, s_end, self.n_days - h

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        df = self._build_df()
        if allow_holdout:
            return df
        _, s_end, _ = self._bounds()
        return df.iloc[: s_end * 24].copy()

    def load_split(self, zone: SplitZone) -> DatasetSplit:
        df = self._build_df()
        s_start, s_end, sel_end = self._bounds()
        if zone == "dev":
            tr, te = df.iloc[: s_start * 24], df.iloc[s_start * 24 : s_end * 24]
        elif zone == "select":
            tr, te = df.iloc[: s_end * 24], df.iloc[s_end * 24 : sel_end * 24]
        else:
            tr, te = df.iloc[: sel_end * 24], df.iloc[sel_end * 24 :]
        return DatasetSplit(
            zone=zone,
            train_df=tr.reset_index(drop=True),
            test_df=te.reset_index(drop=True),
            target_col="Price",
            time_col="Date",
            feature_cols=["Signal"],
        )

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        v_true = split.test_df["Price"].to_numpy(dtype=float)
        c_true = split.test_df["Clearing"].to_numpy(dtype=float)
        is_null = split.test_df["IsNull"].to_numpy(dtype=int)
        bids = np.asarray(y_pred, dtype=float)
        if bids.shape != v_true.shape:
            raise ValueError(f"Expected bid array shape {v_true.shape}, got {bids.shape}")

        filled = (bids > 0.0) & (c_true <= bids)
        net = (v_true - c_true) - self.fee
        hourly_pnl = np.where(filled, net, 0.0)
        bid_on = bids > 0.0
        # Hindsight oracle: buy exactly the hours with positive net edge (same 1 MWh limit as strategy)
        oracle_total = float(np.sum(np.maximum(net, 0.0)))

        n_days = len(v_true) // 24
        daily_pnl = hourly_pnl[: n_days * 24].reshape(n_days, 24).sum(axis=1)
        regimes = ["null" if is_null[d * 24] == 1 else "signal" for d in range(n_days)]
        dates = pd.to_datetime(split.test_df["Date"].iloc[: n_days * 24])
        period_ids = [str(dates.iloc[d * 24].date()) for d in range(n_days)]
        fp = compute_data_fingerprint(
            self.name, split.zone, period_ids, v_true[: n_days * 24], {"fee": self.fee}
        )
        return EvaluationOutput(
            metric_name=self.metric_name,
            higher_is_better=True,
            period_ids=period_ids,
            period_scores=daily_pnl,
            data_fingerprint=fp,
            y_true=v_true[: n_days * 24],
            y_pred=bids[: n_days * 24],
            timestamps=[t.isoformat() for t in dates],
            regimes=regimes,
            extra_metrics={
                "total_PnL": float(np.sum(daily_pnl)),
                "oracle_PnL": oracle_total,
                "capture": float(np.sum(daily_pnl)) / oracle_total if oracle_total > 0 else 0.0,
                "bid_rate": float(np.mean(bid_on)),
                "fill_rate": float(np.mean(filled)),
                "edge_per_fill": float(np.mean(net[filled])) if filled.any() else 0.0,
                # net edge of filled hours minus all bid hours: < 0 adverse, > 0 favorable selection;
                # 0 when every bid fills (no selection happened, e.g. overbidding)
                "adverse_sel": float(np.mean(net[filled]) - np.mean(net[bid_on])) if filled.any() else 0.0,
                "missed_edge": float(np.sum(np.maximum(net, 0.0)[~filled])),
            },
        )

    def load_submission_split(self, allow_holdout: bool = False) -> DatasetSplit:
        """Stand-in for the organisers' test file: 7 unlabelled days after the data."""
        df = self._build_df()
        train = df if allow_holdout else df.iloc[: self._bounds()[2] * 24]
        test = AuctionSimProblem(self.fee, n_days=7, seed=self.seed + 1)._build_df()
        test["Date"] += pd.Timedelta(days=self.n_days)
        test[["Price", "Clearing", "IsNull"]] = np.nan
        return DatasetSplit("submission", train.reset_index(drop=True), test, target_col="Price",
                            time_col="Date", feature_cols=["Signal"])

    def write_submission(self, split: DatasetSplit, y_pred: np.ndarray, path: Path) -> Path:
        """Write one row per test hour: Date, bid (CSV)."""
        out = Path(path).with_suffix(".csv")
        pd.DataFrame({"Date": split.test_df["Date"], "bid": np.asarray(y_pred, dtype=float)}).to_csv(out, index=False)
        return out
