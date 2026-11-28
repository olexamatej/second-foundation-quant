"""Auction & settlement primitives, AuctionSimProblem, and known-answer `selfcheck`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.core import (
    DatasetSplit,
    EvaluationOutput,
    SplitZone,
    compute_data_fingerprint,
)


@dataclass
class Order:
    order_id: str
    qty_mwh: float
    limit_eur: float


@dataclass
class ClearingResult:
    clearing_price: float
    total_qty: float
    buyer_fills: dict[str, float]
    seller_fills: dict[str, float]
    buyer_payments: float
    seller_revenues: dict[str, float]
    auctioneer_cash: float
    buyer_surplus: float
    seller_surplus: float
    total_surplus: float


def clear_double_auction(
    buyers: list[Order],
    sellers: list[Order],
    *,
    pay_as_bid_sellers: bool = False,
) -> ClearingResult:
    """Divisible double auction maximizing declared surplus; uniform price = highest accepted ask."""
    b_sorted = sorted(buyers, key=lambda o: (-o.limit_eur, o.order_id))
    s_sorted = sorted(sellers, key=lambda o: (o.limit_eur, o.order_id))

    buyer_fills = {o.order_id: 0.0 for o in buyers}
    seller_fills = {o.order_id: 0.0 for o in sellers}
    b_rem = {o.order_id: o.qty_mwh for o in buyers}
    s_rem = {o.order_id: o.qty_mwh for o in sellers}

    bi = si = 0
    clearing_price = 0.0
    total_qty = 0.0
    while bi < len(b_sorted) and si < len(s_sorted):
        b, s = b_sorted[bi], s_sorted[si]
        if b.limit_eur < s.limit_eur:
            break
        q = min(b_rem[b.order_id], s_rem[s.order_id])
        if q > 0:
            buyer_fills[b.order_id] += q
            seller_fills[s.order_id] += q
            b_rem[b.order_id] -= q
            s_rem[s.order_id] -= q
            total_qty += q
            clearing_price = s.limit_eur
        if b_rem[b.order_id] <= 1e-12:
            bi += 1
        if s_rem[s.order_id] <= 1e-12:
            si += 1

    buyer_payments = total_qty * clearing_price
    seller_revenues: dict[str, float] = {}
    for s in sellers:
        q = seller_fills[s.order_id]
        seller_revenues[s.order_id] = q * (s.limit_eur if pay_as_bid_sellers else clearing_price)

    total_seller_rev = sum(seller_revenues.values())
    auctioneer_cash = buyer_payments - total_seller_rev

    buyer_surplus = sum(buyer_fills[b.order_id] * (b.limit_eur - clearing_price) for b in buyers)
    seller_surplus = sum(
        seller_revenues[s.order_id] - seller_fills[s.order_id] * s.limit_eur for s in sellers
    )
    total_surplus = buyer_surplus + seller_surplus + auctioneer_cash

    return ClearingResult(
        clearing_price=clearing_price,
        total_qty=total_qty,
        buyer_fills=buyer_fills,
        seller_fills=seller_fills,
        buyer_payments=buyer_payments,
        seller_revenues=seller_revenues,
        auctioneer_cash=auctioneer_cash,
        buyer_surplus=buyer_surplus,
        seller_surplus=seller_surplus,
        total_surplus=total_surplus,
    )


def settle_trade(
    power_mw: float,
    duration_h: float,
    buy_price_eur_mwh: float,
    sell_price_eur_mwh: float,
    fee_eur_mwh: float = 0.0,
) -> dict[str, float]:
    """Explicit MW -> MWh conversion and cash-sign accounting (negative buy price increases cash)."""
    if duration_h <= 0:
        raise ValueError("duration_h must be positive; never infer interval length from row index.")
    energy_mwh = power_mw * duration_h
    buy_cash = -energy_mwh * buy_price_eur_mwh
    sell_cash = energy_mwh * sell_price_eur_mwh
    fees = 2.0 * abs(energy_mwh) * fee_eur_mwh
    return {
        "energy_mwh": energy_mwh,
        "buy_cash": buy_cash,
        "sell_cash": sell_cash,
        "fees": fees,
        "net_pnl": buy_cash + sell_cash - fees,
    }


def expected_bid_pnl(
    bid: float,
    scenarios: list[tuple[float, float, float]],
    *,
    pay_as_bid: bool = False,
) -> float:
    """Expected PnL of a 1 MWh buy limit bid over joint (prob, clearing_C, settle_V) scenarios."""
    ev = 0.0
    for prob, c_price, v_price in scenarios:
        if c_price <= bid:
            paid = bid if pay_as_bid else c_price
            ev += prob * (v_price - paid)
    return float(ev)


def as_of_join(
    decisions: pd.DataFrame,
    forecasts: pd.DataFrame,
    *,
    key: str = "product",
    decision_col: str = "decision_at",
    published_col: str = "published_at",
) -> pd.DataFrame:
    """Strictly causal as-of join: published_at <= decision_at per product."""
    d_sorted = decisions.sort_values(decision_col).reset_index(drop=True)
    f_sorted = forecasts.sort_values(published_col).reset_index(drop=True)
    return pd.merge_asof(
        d_sorted,
        f_sorted,
        left_on=decision_col,
        right_on=published_col,
        by=key,
        direction="backward",
        allow_exact_matches=True,
    )


def battery_2step_oracle(
    p0: float,
    p1: float,
    *,
    cap_mwh: float = 1.0,
    max_mw: float = 1.0,
    eta_chg: float = 0.9,
    eta_dis: float = 1.0,
) -> float:
    """Exact 2-hour battery oracle respecting power limit, storage cap, and charging efficiency."""
    grid_in = min(max_mw, cap_mwh / eta_chg)
    stored = grid_in * eta_chg
    grid_out = min(max_mw, stored * eta_dis)
    return max(0.0, grid_out * p1 - grid_in * p0)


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
        """Run known-answer accounting & mechanism checks from problem-set #1-5 and #7 (#6 is prose-only)."""
        results: list[tuple[str, bool, str]] = []

        # #1 Clearing & payment rules (uniform vs seller pay-as-bid)
        buyers = [Order("B1", 1.0, 100.0), Order("B2", 2.0, 70.0)]
        sellers = [Order("S1", 2.0, 40.0), Order("S2", 2.0, 60.0)]
        u = clear_double_auction(buyers, sellers, pay_as_bid_sellers=False)
        pab = clear_double_auction(buyers, sellers, pay_as_bid_sellers=True)
        ok1 = (
            abs(u.clearing_price - 60.0) < 1e-9
            and abs(u.buyer_payments - 180.0) < 1e-9
            and abs(u.total_surplus - 100.0) < 1e-9
            and abs(pab.seller_revenues["S1"] - 80.0) < 1e-9
            and abs(pab.seller_revenues["S2"] - 60.0) < 1e-9
            and abs(pab.auctioneer_cash - 40.0) < 1e-9
            and abs(pab.total_surplus - 100.0) < 1e-9
        )
        results.append(
            ("#1 Clearing (60/180/100 + PAB 80/60/40)", ok1, f"P={u.clearing_price}, S={u.total_surplus}")
        )

        # #2 MW vs MWh and negative buy price (28 EUR, not 112)
        s2 = settle_trade(power_mw=4.0, duration_h=0.25, buy_price_eur_mwh=-20.0, sell_price_eur_mwh=10.0, fee_eur_mwh=1.0)
        ok2 = abs(s2["energy_mwh"] - 1.0) < 1e-9 and abs(s2["net_pnl"] - 28.0) < 1e-9
        results.append(("#2 MW/MWh & negative price (28 EUR)", ok2, f"net_pnl={s2['net_pnl']}"))

        # #3 Joint (C, V) bid profiles: uniform [0,15,12,2], PAB [0,15,2,-24]
        scens = [(0.5, 40.0, 70.0), (0.3, 60.0, 50.0), (0.2, 80.0, 30.0)]
        bids = [0.0, 40.0, 60.0, 80.0]
        u_prof = [round(expected_bid_pnl(b, scens, pay_as_bid=False), 6) for b in bids]
        p_prof = [round(expected_bid_pnl(b, scens, pay_as_bid=True), 6) for b in bids]
        ok3 = u_prof == [0.0, 15.0, 12.0, 2.0] and p_prof == [0.0, 15.0, 2.0, -24.0]
        results.append(("#3 Joint (C,V) profiles (uniform/PAB)", ok3, f"u={u_prof} pab={p_prof}"))

        # #4 Better MAE can yield worse PnL (A: MAE=26.5 PnL=-1 vs B: MAE=44.5 PnL=+50)
        v_true = np.array([49.0, 100.0])
        c_known = 50.0
        pred_a = np.array([51.0, 49.0])
        pred_b = np.array([0.0, 60.0])
        mae_a = float(np.mean(np.abs(v_true - pred_a)))
        mae_b = float(np.mean(np.abs(v_true - pred_b)))
        pnl_a = float(np.sum(np.where(pred_a > c_known, v_true - c_known, 0.0)))
        pnl_b = float(np.sum(np.where(pred_b > c_known, v_true - c_known, 0.0)))
        ok4 = abs(mae_a - 26.5) < 1e-9 and abs(mae_b - 44.5) < 1e-9 and pnl_a == -1.0 and pnl_b == 50.0
        results.append(("#4 Forecast MAE vs Decision PnL (-1 vs +50)", ok4, f"A={pnl_a}, B={pnl_b}"))

        # #5 As-of join: decision at 10:00 sees 09:00 forecast (100), NOT 10:05 revision (130)
        dec = pd.DataFrame({"product": ["P1"], "decision_at": pd.to_datetime(["2026-01-01 10:00"])})
        fc = pd.DataFrame(
            {
                "product": ["P1", "P1"],
                "published_at": pd.to_datetime(["2026-01-01 09:00", "2026-01-01 10:05"]),
                "forecast": [100.0, 130.0],
            }
        )
        joined = as_of_join(dec, fc)
        ok5 = float(joined["forecast"].iloc[0]) == 100.0
        results.append(("#5 As-of join (published_at <= decision_at)", ok5, f"seen={joined['forecast'].iloc[0]}"))

        # #7 Battery 2-step oracle: 70 EUR (not 80, not 77.78)
        b7 = battery_2step_oracle(20.0, 100.0, cap_mwh=1.0, max_mw=1.0, eta_chg=0.9, eta_dis=1.0)
        ok7 = abs(b7 - 70.0) < 1e-9
        results.append(("#7 Battery 2-step oracle (70 EUR)", ok7, f"profit={b7}"))

        return results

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
        if zone == "search":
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

    def write_submission(self, split: DatasetSplit, y_pred: np.ndarray, path: Path) -> Path:
        """Write one row per test hour: Date, bid (CSV)."""
        out = Path(path).with_suffix(".csv")
        pd.DataFrame({"Date": split.test_df["Date"], "bid": np.asarray(y_pred, dtype=float)}).to_csv(out, index=False)
        return out
