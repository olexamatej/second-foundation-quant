"""Historical value of FUEL_LIMITS (bot/fuel_live.py) at 60/180 MW, 10 orders/side, on the 550-day archive engine.

Re-settles recorded v2rb predictions (runs/research/sizing/v2rb/rec_*.parquet, 2023-07..2024-12) with the h1_hist
engine (zero-team curve re-clear, realised − K·net, agg20_0.5 = v2rs ladder). Three books per hour:
  base   = limits off D̂ + shift (what v2rs submits with FUEL_LIMITS off)
  always = limits off the fuel D̂ (fuel_live.forecast: ridge on v1 features + gate-eligible gas/coal/CO2 costs,
           walk-forward fit with cutoff = the day's gate, shift 0)
  trail  = the live rule: per side, use `always` only if that side's impact-free shadow edge (fill at DA, the
           ladder's tranches, fuel minus base) summed over settled days in [D−28 d, gate) is > 0 with ≥ 7 days.
  nice -n 19 .venv/bin/python research/fuel_limits_check/hist.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "sizing"))
sys.path.insert(0, str(ROOT / "research" / "aggr" / "h1_hist"))
import run as h1  # noqa: E402
from bot import _v1_core as v1, _v2_core as v2, backtest as bk, fuel_live  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from sf_harness.problems.wind_tail_replay import archive_quotes  # noqa: E402

HERE = Path(__file__).resolve().parent
SIZER, N = "agg20_0.5", 10


def fuel_dhat(rec):
    a = v2.training_arrays()
    row = {t: i for i, t in enumerate(a["t"])}
    quotes = archive_quotes()
    out = np.full(len(rec), np.nan)
    for day, idx in rec.groupby("day").indices.items():
        d = pd.Timestamp(day, tz="UTC")
        gate = d - pd.Timedelta(hours=12)
        q = fuel_live.quote_values(quotes.get(d.date().isoformat(), []), d, gate)
        if q is None:
            continue
        ts = [int(t.value) for t in rec["delivery_utc"].iloc[idx]]  # ns (the parquet column is µs)
        ok = [(i, t) for i, t in zip(idx, ts) if t in row]
        if not ok:
            continue
        F = a["F"][[row[t] for _, t in ok]]
        ok = [i for i, _ in ok]
        X = np.column_stack((F, np.broadcast_to(fuel_live.fuel_costs(q[None, :]), (len(F), 2))))
        out[ok] = v1.ridge_predict(fuel_live.fitted(min(gate.value, int(a["t"].max()) + 1)), X)
    return out


def shadow(rec, px, limit):
    """Per (day, side): impact-free PnL(fuel book) − PnL(base book), like fuel_live.settled_edge."""
    rows = []
    for r in rec.itertuples(index=False):
        t = r.delivery_utc
        if not np.isfinite(r.d_fuel) or t not in px.index:
            continue
        da, re = px.loc[t, "da"], px.loc[t, "realised"]
        ob = h1.book(SIZER, r.s_hat, r.d_hat + r.shift, limit, N, t.hour)
        of = h1.book(SIZER, r.s_hat, r.d_fuel, limit, N, t.hour)
        e = sum(bk.settle(s, p, v, da, re)[1] for s, p, v in of) - sum(bk.settle(s, p, v, da, re)[1] for s, p, v in ob)
        if ob:
            rows.append((r.day, ob[0][0], e))
    return pd.DataFrame(rows, columns=["day", "side", "edge"]).groupby(["day", "side"])["edge"].sum().unstack(fill_value=0.0)


def trailing_use(sh, days):
    """Live selection: settled days p with p ≥ D−28 d and p+1 d ≤ gate (D−12 h) → p ≤ D−2."""
    sh.index = pd.to_datetime(sh.index)
    use = {}
    for day in days:
        d = pd.Timestamp(day)
        w = sh[(sh.index >= d - pd.Timedelta(days=28)) & (sh.index <= d - pd.Timedelta(days=2))]
        use[day] = {s: len(w) >= fuel_live.MIN_DAYS and w.get(s, pd.Series(dtype=float)).sum() > 0 for s in ("buy", "sell")}
    return use


def settle(rec, px, curves, limit, pick):
    out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index or not np.isfinite(px.loc[t, "realised"]):
                continue
            side = "buy" if r.s_hat > 0 else "sell"
            d = r.d_fuel if pick(day, side) and np.isfinite(r.d_fuel) else r.d_hat + r.shift
            ob = h1.book(SIZER, r.s_hat, d, limit, N, t.hour)
            if not ob:
                continue
            b0, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            pnl += net * (px.loc[t, "realised"] - REALISED_K_IMBALANCE * net - px.loc[t, "da"] - (p - b0))
        out.append((day, pnl))
    return pd.Series(dict(out))


def stats(d):
    d = d.dropna()
    m = d.groupby(pd.to_datetime(d.index).to_period("M")).sum()
    return dict(n=len(d), mean=round(d.mean(), 1), t=round(d.mean() / d.std(ddof=1) * np.sqrt(len(d)), 2),
                worst=round(d.min()), months_pos=int((m > 0).sum()), months_neg=int((m < 0).sum()))


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    rec["day"] = rec["day"].astype(str)
    rec["d_fuel"] = fuel_dhat(rec)
    ok = np.isfinite(rec["d_fuel"])
    print(f"fuel D̂ coverage {ok.mean():.3f}", flush=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")
    da = px["da"].reindex(rec["delivery_utc"]).to_numpy()
    print(f"DA MAE: base D̂+shift {np.nanmean(np.abs(rec['d_hat'] + rec['shift'] - da)):.2f}, "
          f"base D̂ {np.nanmean(np.abs(rec['d_hat'] - da)):.2f}, fuel D̂ {np.nanmean(np.abs(rec['d_fuel'] - da)):.2f}")
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    rows = []
    for L in (60.0, 180.0):
        sh = shadow(rec, px, L)
        use = trailing_use(sh.copy(), sorted(rec["day"].unique()))
        on = pd.DataFrame(use).T
        print(f"{L:g} MW trailing rule active share: buy {on['buy'].mean():.2f} sell {on['sell'].mean():.2f}", flush=True)
        base = settle(rec, px, curves, L, lambda day, side: False)
        always = settle(rec, px, curves, L, lambda day, side: True)
        trail = settle(rec, px, curves, L, lambda day, side: use[day][side])
        daily = pd.DataFrame({"base": base, "always": always, "trail": trail,
                              "use_buy": on["buy"], "use_sell": on["sell"],
                              "shadow_buy": sh.get("buy"), "shadow_sell": sh.get("sell")})
        daily.to_csv(HERE / f"hist_daily_{L:g}.csv")
        for name in ("always", "trail"):
            for w, x in (("all", daily), ("last90", daily.iloc[-90:])):
                rows.append(dict(limit=L, cand=name, window=w, base_mean=round(x["base"].mean()), **stats(x[name] - x["base"])))
        print(pd.DataFrame(rows[-4:]).to_string(), flush=True)
    pd.DataFrame(rows).to_csv(HERE / "hist_summary.csv", index=False)


if __name__ == "__main__":
    main()
