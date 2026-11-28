"""Walk-forward backtest of v0 vs v1 on local history, with fills and price impact from the DA curves.

  uv run python bot/_v1_backtest.py [--mw 180] [--refit-days 7]

No API calls. Each delivery day d trains only on rows with delivery_utc < gate(d) (= d−1 12:00 UTC).
Fills: our order is added to that hour's zero-team supply/demand curves and the auction is re-cleared, so
both the fill and the DA price we pay include our own impact. The realised price is the zero-team value
(the live realised price may also react to our position; that part is not observable in history).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import _v1_core as core  # noqa: E402
from bot import strategy as v0  # noqa: E402

CAP, FLOOR = 4000.0, -500.0  # taker prices; any value outside the DA range behaves the same


def load_curves(hist_dir: Path) -> dict[pd.Timestamp, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    c = pd.concat([pd.read_parquet(f) for f in sorted(hist_dir.glob("day_ahead_curves/*.parquet"))])
    c["delivery_utc"] = pd.to_datetime(c["delivery_utc"], utc=True)
    out = {}
    for t, g in c.groupby("delivery_utc", sort=False):
        out[t] = (g["price_eur_mwh"].to_numpy(), g["cumulative_supply_mw"].to_numpy(),
                  g["cumulative_demand_mw"].to_numpy())
    return out


def clear(pr, S, D, side: str | None = None, p: float = 0.0, v: float = 0.0) -> tuple[float, float]:
    """Clearing price and our fill (MW) after adding one limit order to the step curves."""
    if side is None or v <= 0:
        i = int(np.argmax(S >= D))
        return float(pr[i]), 0.0
    grid = np.union1d(pr, [p])
    si = np.clip(np.searchsorted(pr, grid, side="right") - 1, 0, len(pr) - 1)  # supply: last price <= x
    di = np.clip(np.searchsorted(pr, grid, side="left"), 0, len(pr) - 1)  # demand: first price >= x
    s, d = S[si].astype(float), D[di].astype(float)
    if side == "buy":
        d = d + v * (grid <= p)
    else:
        s = s + v * (grid >= p)
    ok = s >= d
    if not ok.any():
        return float(grid[-1]), (v if side == "buy" else 0.0)
    i = int(np.argmax(ok))
    x = float(grid[i])
    if side == "buy":
        fill = v if x < p else (float(np.clip(s[i] - (d[i] - v), 0, v)) if x == p else 0.0)
    else:
        fill = v if x > p else (float(np.clip(d[i] - (s[i] - v), 0, v)) if x == p else 0.0)
    return x, fill


K_REAL = 0.0195  # EUR/MWh realised-price move per MW of our net position (discovery: research/discovery.md)


def settle(rows: pd.DataFrame, orders: pd.DataFrame, curves, k_real: float = K_REAL) -> pd.DataFrame:
    """orders: delivery_utc, side, price, mw (≤1 order per hour). Returns per-hour fills and PnL.

    Our filled position is a system imbalance, so the realised price moves against us by k_real × fill."""
    o = orders.merge(rows[["delivery_utc", "day_ahead_price_eur_mwh", "realised_price_eur_mwh"]], on="delivery_utc")
    res = []
    for r in o.itertuples(index=False):
        cv = curves.get(r.delivery_utc)
        if cv is None:
            continue
        base, _ = clear(*cv)
        x, fill = clear(*cv, side=r.side, p=r.price, v=r.mw)
        da = r.day_ahead_price_eur_mwh + (x - base)  # historical DA + our impact
        sgn = 1.0 if r.side == "buy" else -1.0
        realised = r.realised_price_eur_mwh - sgn * k_real * fill
        res.append((r.delivery_utc, r.side, fill, da, sgn * fill * (realised - da), x - base))
    return pd.DataFrame(res, columns=["delivery_utc", "side", "fill_mw", "da_paid", "pnl", "impact"])


def enrich(hist: pd.DataFrame, hist_dir: Path) -> pd.DataFrame:
    """Join gate-time fuel quotes and trailing realised spreads (both causal by construction)."""
    q = pd.concat([pd.read_parquet(f) for f in sorted(hist_dir.glob("commodity_quotes/*.parquet"))])
    dts = pd.to_datetime(hist["delivery_day"]).dt.tz_localize("UTC")
    fuel = core.fuel_for_days(q, dts).ffill().bfill()
    h = hist.assign(delivery_day_ts=dts).merge(fuel, on="delivery_day_ts", how="left")
    rec = core.recent_spreads(pd.DataFrame({"delivery_utc": hist["delivery_utc"], "spread": hist["spread_eur_mwh"]}), dts)
    return h.merge(rec, on="delivery_utc", how="left").drop(columns="delivery_day_ts")


def walk_forward(hist: pd.DataFrame, start: pd.Timestamp, refit_days: int, lam: float,
                 drop: tuple[str, ...] = ()) -> pd.DataFrame:
    """Out-of-sample predictions of spread (s_hat) and DA (d_hat) for every row with day >= start."""
    provs = core.providers(hist.columns)
    F = core.features(hist.drop(columns=[c for c in hist.columns if c.startswith(drop)] if drop else []), provs)
    X = F.to_numpy()
    y_s = hist["spread_eur_mwh"].to_numpy()
    y_d = hist["day_ahead_price_eur_mwh"].to_numpy()
    day = pd.to_datetime(hist["delivery_day"]).dt.tz_localize("UTC")
    gate = pd.to_datetime(hist["gate_utc"], utc=True)
    out = pd.DataFrame(index=hist.index, columns=["s_hat", "d_hat"], dtype=float)
    days = sorted(day[day >= start].unique())
    for k in range(0, len(days), refit_days):
        block = days[k:k + refit_days]
        cutoff = gate[day == block[0]].iloc[0]
        tr = (hist["delivery_utc"] < cutoff).to_numpy()
        ms = core.ridge_fit(X[tr], y_s[tr], lam)
        md = core.ridge_fit(X[tr], y_d[tr], lam)
        te = day.isin(block).to_numpy()
        out.loc[te, "s_hat"] = core.ridge_predict(ms, X[te])
        out.loc[te, "d_hat"] = core.ridge_predict(md, X[te])
    return out


def v0_orders(hist: pd.DataFrame, start: pd.Timestamp, mw: float) -> pd.DataFrame:
    spreads = pd.DataFrame({"delivery_utc": hist["delivery_utc"], "spread": hist["spread_eur_mwh"]})
    rows = []
    for d, g in hist[pd.to_datetime(hist["delivery_day"]).dt.tz_localize("UTC") >= start].groupby("delivery_day"):
        gate = pd.Timestamp(g["gate_utc"].iloc[0]).tz_convert("UTC")
        brief = {"market_timezone": "UTC", "products": list(g["delivery_utc"]),
                 "order_constraints": {"price_cap_eur_mwh": CAP, "price_floor_eur_mwh": FLOOR,
                                       "max_buy_mw_per_product": mw, "max_sell_mw_per_product": mw}}
        for o in v0.decide(brief, spreads[spreads["delivery_utc"] < gate]):
            rows.append((o["delivery_utc"], o["side"], o["price_eur_mwh"], o["volume_mw"]))
    return pd.DataFrame(rows, columns=["delivery_utc", "side", "price", "mw"])


def v1_orders(hist: pd.DataFrame, pred: pd.DataFrame, mw: float, k: float, rule: str, margin: float) -> pd.DataFrame:
    """rule='taker': trade sign(s_hat) at cap/floor when |s_hat| > k.
    rule='limit': same side choice, but limit at R̂ ∓ margin with R̂ = d_hat + s_hat (fills only if DA is on our side).
    rule='both': buy at R̂−margin and sell at R̂+margin every hour (at most one side fills).
    rule='sized': volume = min(mw, (|s_hat| − k)/(2·K_REAL)) (optimum of v·(edge − K·v)), limit R̂ ∓ (K·v + margin)."""
    m = pred["s_hat"].notna()
    h, p = hist[m], pred[m]
    r_hat = p["d_hat"] + p["s_hat"]
    rows = []
    if rule == "both":
        for t, rh in zip(h["delivery_utc"], r_hat):
            rows += [(t, "buy", rh - margin, mw), (t, "sell", rh + margin, mw)]
        return pd.DataFrame(rows, columns=["delivery_utc", "side", "price", "mw"])
    for t, s, rh in zip(h["delivery_utc"], p["s_hat"], r_hat):
        if abs(s) <= k:
            continue
        side = "buy" if s > 0 else "sell"
        if rule == "sized":
            v = min(mw, (abs(s) - k) / (2 * K_REAL))
            adj = K_REAL * v + margin
            rows.append((t, side, rh - adj if side == "buy" else rh + adj, v))
            continue
        if rule == "taker":
            price = CAP if side == "buy" else FLOOR
        else:
            price = rh - margin if side == "buy" else rh + margin
        rows.append((t, side, price, mw))
    return pd.DataFrame(rows, columns=["delivery_utc", "side", "price", "mw"])


def summarize(name: str, res: pd.DataFrame, end: pd.Timestamp) -> dict:
    out = {"strategy": name}
    daily = res.groupby(res["delivery_utc"].dt.floor("D"))["pnl"].sum()
    for n in (30, 90, 180, 10_000):
        lo = end - pd.Timedelta(days=n)
        r = res[res["delivery_utc"] >= lo]
        dd = daily[daily.index >= lo]
        tag = "all" if n == 10_000 else f"{n}d"
        out[f"pnl_{tag}"] = round(r["pnl"].sum())
        out[f"hrs_{tag}"] = int((r["fill_mw"] > 0).sum())
        if n in (180, 10_000):
            out[f"sharpe_d_{tag}"] = round(dd.mean() / dd.std() * np.sqrt(365), 2) if dd.std() > 0 else np.nan
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mw", type=float, default=180.0)
    ap.add_argument("--refit-days", type=int, default=7)
    ap.add_argument("--lam", type=float, default=50.0)
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--variants", action="store_true", help="Feature-set ablation only")
    args = ap.parse_args()
    hist = core.load_history()
    hist_dir = sorted((core.ROOT / "data" / "history").glob("*/prices_hourly"))[0].parent
    start = pd.Timestamp(args.start, tz="UTC")
    curves = load_curves(hist_dir)
    end = hist["delivery_utc"].max() + pd.Timedelta(hours=1)
    hist = enrich(hist, hist_dir)
    if args.variants:
        for name, drop in (("base", ("gas", "coal", "co2", "recent_")), ("+fuel", ("recent_",)),
                           ("+recent", ("gas", "coal", "co2")), ("+fuel+recent", ())):
            pr = walk_forward(hist, start, args.refit_days, args.lam, drop)
            m = pr["s_hat"].notna()
            res = summarize(name, settle(hist, v1_orders(hist, pr, args.mw, 0, "limit", 5), curves), end)
            print(f"{name:14s} corr={np.corrcoef(pr.loc[m, 's_hat'], hist.loc[m, 'spread_eur_mwh'])[0, 1]:.3f} {res}")
        return
    pred = walk_forward(hist, start, args.refit_days, args.lam)
    m = pred["s_hat"].notna()
    s = hist.loc[m, "spread_eur_mwh"]
    print(f"OOS corr(s_hat, spread)={np.corrcoef(pred.loc[m, 's_hat'], s)[0, 1]:.3f}  "
          f"corr(d_hat, DA)={np.corrcoef(pred.loc[m, 'd_hat'], hist.loc[m, 'day_ahead_price_eur_mwh'])[0, 1]:.3f}")
    rows = [summarize("v0", settle(hist, v0_orders(hist, start, args.mw), curves), end)]
    for k in (0, 5, 10, 20):
        rows.append(summarize(f"v1 taker k={k}", settle(hist, v1_orders(hist, pred, args.mw, k, "taker", 0), curves), end))
    for k, mg in ((0, 0), (0, 5), (5, 5), (10, 10)):
        rows.append(summarize(f"v1 limit k={k} m={mg}",
                              settle(hist, v1_orders(hist, pred, args.mw, k, "limit", mg), curves), end))
    for mg in (5, 10, 20):
        rows.append(summarize(f"v1 both m={mg}", settle(hist, v1_orders(hist, pred, args.mw, 0, "both", mg), curves), end))
    pd.set_option("display.width", 250)
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
