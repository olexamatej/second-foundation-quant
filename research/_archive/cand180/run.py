"""Coastal wind + v2rb-hourly-da-bias (hourly_da_delta_2024q23.csv via dump_hourly_da.py) (origin/feat/live-round-inspector 0840a2b, English Channel) at 60/180 MW, 10 orders/side, vs live v2rs.
Re-settles recorded v2rb predictions (runs/research/sizing/v2rb/rec_*.parquet) with the h1_hist engine
(zero-team curve re-clear + realised − K·net). Candidate = s_hat + coastal Δspread dumped from the harness
(dump_coastal.py → coastal_delta_2024q23.csv; covers 2024-04-01..2024-09-30 only).
  nice -n 19 .venv/bin/python research/cand180/run.py
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "sizing")); sys.path.insert(0, str(ROOT / "research" / "aggr" / "h1_hist"))
import run as h1  # noqa: E402
import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

HERE = Path(__file__).resolve().parent


def settle(rec, px, curves, limit, col, dcol="d0"):
    out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            ob = h1.book("agg20_0.5", getattr(r, col), r.d_hat + r.shift + getattr(r, dcol), limit, 10, t.hour)
            cv = curves.get(t)
            if not ob or cv is None or t not in px.index or not np.isfinite(px.loc[t, "realised"]):
                continue
            b0, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            pnl += net * (px.loc[t, "realised"] - REALISED_K_IMBALANCE * net - px.loc[t, "da"] - (p - b0))
        out.append((day, pnl))
    return pd.Series(dict(out))


def stats(d):
    d = d.dropna()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 2 else np.nan
    return dict(n=len(d), mean=d.mean(), total=d.sum(), t=t, worst=d.min(), worst_day=str(d.idxmin()))


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    dl = pd.read_csv(HERE / "coastal_delta_2024q23.csv", parse_dates=["delivery_utc"])
    rec = rec.merge(dl[["delivery_utc", "delta"]], on="delivery_utc", how="inner")
    rec["s_cand"] = rec["s_hat"] + rec["delta"]
    dd = pd.read_csv(HERE / "hourly_da_delta_2024q23.csv", parse_dates=["delivery_utc"])
    rec = rec.merge(dd, on="delivery_utc", how="left")
    rec["d_delta"] = rec["d_delta"].fillna(0.0)
    rec["d0"] = 0.0
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    rows = []
    for L in (180.0, 60.0, 20.0):
        b = settle(rec, px, curves, L, "s_hat")
        for name, c in (("coastal", settle(rec, px, curves, L, "s_cand")), ("hourly_da", settle(rec, px, curves, L, "s_hat", "d_delta"))):
            d = c - b
            pd.DataFrame({"base": b, "cand": c, "diff": d}).to_csv(HERE / f"daily_{name}_{L:g}.csv")
            for w, x in (("30d", d.iloc[-30:]), ("90d", d.iloc[-90:]), ("all", d)):
                rows.append(dict(cand=name, limit=L, window=w, base_mean=b.loc[x.index].mean(), **stats(x)))
        print(pd.DataFrame(rows[-6:]).round(2).to_string(), flush=True)
    pd.DataFrame(rows).round(3).to_csv(HERE / "summary.csv", index=False)


if __name__ == "__main__":
    main()
