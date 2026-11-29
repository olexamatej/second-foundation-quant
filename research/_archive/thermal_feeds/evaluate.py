"""(b) predictiveness by quarter + (c) re-weighting variants settled at 60/180 MW vs v2rs / v2rb.

Baseline Ŝ = recorded walk-forward v2rb Ŝ (runs/research/sizing/v2rb/rec_*) + geometry solar adj (research/solar180/out),
i.e. live v2rb/v2rs Ŝ. Variant Ŝ = baseline + ΔŜ from out/components.parquet. Settlement = research/solar180/hist.py
engine (zero-team DA curve re-clear, realised − K·net) with K = 0.028 EUR/MWh per MW, 10 orders/side, books v2rs (agg20_0.5)
and v2rb (top0). Writes out/daily_*.csv and out/summary.csv / out/predictive.csv.

  nice -n 19 .venv/bin/python research/thermal_feeds/evaluate.py
"""
from __future__ import annotations

import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "sizing"))
import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

OUT = ROOT / "research" / "thermal_feeds" / "out"
K_IMPACT = 0.028


def variants(r: pd.DataFrame) -> dict[str, np.ndarray]:
    # walk-forward de-meaned thermal piece: minus its trailing 30-day mean (pieces are gate-known)
    daily = r.groupby("day")["p_thermal"].mean()
    trail = daily.shift(1).rolling(30, min_periods=5).mean()
    th_dev = r["p_thermal"] - r["day"].map(trail).fillna(r["p_thermal"].mean())
    v = {
        "base": np.zeros(len(r)),
        "thermal_x1.5": 0.5 * r["p_thermal"],
        "thermal_dev_x1.5": 0.5 * th_dev,
        "thermal_off": -r["p_thermal"],
        "ro_x1.5": 0.5 * r["p_ro"],
        "ro_off": -r["p_ro"],
        "solar_rev_off": -r["p_solar_rev"],
        "wind_rev_x1.5": 0.5 * r["p_wind_rev"],
        "combo": 0.5 * th_dev - r["p_solar_rev"] + 0.5 * r["p_wind_rev"],
    }
    return {k: np.asarray(x, float) for k, x in v.items()}


_G: dict = {}


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle(job):
    sz, var, limit = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    fn, rows = ev._sizer(sz), []
    for r in rec.itertuples(index=False):
        t = r.delivery_utc
        s = r.s_base + getattr(r, "d_" + var.replace(".", "_"))
        ob = fn(s, r.d_hat + r.shift, limit, 10, -500.0, 4000.0)
        cv = curves.get(t)
        if not ob or cv is None or t not in px.index:
            rows.append((r.day, 0.0)); continue
        pr = px.loc[t]
        if not np.isfinite(pr["realised"]):
            continue
        b0, p, fills = clear_book(*cv, ob)
        net = sum(f if s_ == "buy" else -f for (s_, _, _), f in zip(ob, fills))
        rows.append((r.day, net * (pr["realised"] - K_IMPACT * net - (pr["da"] + (p - b0)))))
    d = pd.DataFrame(rows, columns=["day", "pnl"]).groupby("day")["pnl"].sum()
    return sz, var, limit, d


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else np.nan


def predictive(r: pd.DataFrame) -> pd.DataFrame:
    r = r.assign(resid=r["spread"] - r["s_base"], q=r["delivery_utc"].dt.to_period("Q").astype(str))
    last = r["delivery_utc"] >= r["delivery_utc"].max() - pd.Timedelta(days=90)
    groups = [(q, r[r["q"] == q]) for q in sorted(r["q"].unique())] + [("last90d", r[last]), ("all", r)]
    rows = []
    for name, g in groups:
        row = {"period": name, "hours": len(g),
               "corr_ro_gap": g["returning_outage_mw"].corr(g["thermal_gap"]),
               "gap_mean": g["thermal_gap"].mean(),
               "spread_ro>2GW": g.loc[g["returning_outage_mw"] > 2000, "spread"].mean(),
               "n_ro>2GW": int((g["returning_outage_mw"] > 2000).sum()),
               "spread_ro<=2GW": g.loc[g["returning_outage_mw"] <= 2000, "spread"].mean()}
        for p in ("p_thermal", "p_ro", "p_solar_rev", "p_wind_rev", "p_load_rev"):
            x = g[p] - g[p].mean()
            row[f"slope_resid~{p}"] = float((x * (g["resid"] - g["resid"].mean())).sum() / (x ** 2).sum())
            row[f"corr_spread~{p}"] = g[p].corr(g["spread"])
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    adj = pd.read_csv(ROOT / "research/solar180/out/adj_0of1.csv")
    adj["delivery_utc"] = pd.to_datetime(adj["delivery_utc"], utc=True)
    comp = pd.read_parquet(OUT / "components.parquet")
    rec = rec.merge(adj.drop_duplicates("delivery_utc")[["delivery_utc", "adj"]], on="delivery_utc") \
             .merge(comp, on="delivery_utc")
    rec["s_base"] = rec["s_hat"] + rec["adj"]
    V = variants(rec)
    for k, x in V.items():
        rec["d_" + k.replace(".", "_")] = x
    pr = predictive(rec)
    pr.to_csv(OUT / "predictive.csv", index=False)
    print(pr.round(3).to_string(), flush=True)
    for k, x in V.items():
        print(f"ΔŜ {k:18s} mean {x.mean():+.2f} sd {x.std():.2f} side flips {np.mean(np.sign(rec.s_base + x) != np.sign(rec.s_base)):.1%}")
    print("rows", len(rec), "days", rec["day"].nunique(), flush=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    jobs = [(sz, var, L) for L in (180.0, 60.0) for sz in ("agg20_0.5", "top0") for var in V]
    res = {}
    with Pool(4, initializer=_init, initargs=(rec, px, curves)) as pool:
        for sz, var, L, d in pool.imap_unordered(settle, jobs):
            res[(sz, var, L)] = d
            print("done", sz, var, L, round(d.sum()), flush=True)
    rows = []
    for (sz, var, L), d in res.items():
        b = res[(sz, "base", L)]
        x = (d - b).dropna()
        days = pd.to_datetime(pd.Series(x.index.astype(str)))
        q = days.dt.to_period("Q").astype(str).to_numpy()
        n_ho = int(round(len(x) * 0.3))
        row = {"book": "v2rs" if sz.startswith("agg") else "v2rb", "MW": L, "variant": var,
               "base_eur_d": b.mean(), "delta_eur_d": x.mean(), "t": tstat(x), "pct_pos": (x > 0).mean(),
               "holdout30_delta": x.iloc[-n_ho:].mean(), "holdout30_t": tstat(x.iloc[-n_ho:]),
               "last90_delta": x.iloc[-90:].mean(), "last90_t": tstat(x.iloc[-90:])}
        for qq in sorted(set(q)):
            row[qq] = x[q == qq].mean()
        rows.append(row)
        pd.DataFrame({"day": x.index, "delta": x.values}).to_csv(OUT / f"daily_{row['book']}_{var}_{L:g}.csv", index=False)
    s = pd.DataFrame(rows).sort_values(["book", "MW", "variant"])
    s.to_csv(OUT / "summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(s[["book", "MW", "variant", "base_eur_d", "delta_eur_d", "t", "pct_pos", "holdout30_delta", "holdout30_t",
             "last90_delta", "last90_t"]].round(2).to_string())


if __name__ == "__main__":
    main()
