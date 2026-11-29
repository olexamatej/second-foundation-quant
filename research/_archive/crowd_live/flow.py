"""Task 1: crowd (other teams) net DA flow per hour on every cached live day + residual test.

Read-only. Inputs: research/scripts/live_impact/cache (curves_*.json 2025-01-01..02-17, data_*.json ..02-12),
own fills from the frozen live log (pnl.jsonl). No API calls.

others_lim = filled team limit orders from the curves (thermal artefacts removed: steps > 20 MW priced > −89.85)
             minus our own fill.
others     = others_lim + estimated buys at the 1200 cap (needs the outlook load blend → only days with data_*.json).
resid      = realised − DA − fundamentals model fitted on zero-team history (analyze.fit_history).

  .venv/bin/python research/crowd_live/flow.py [/tmp/sfx/snap/pnl.jsonl]
Writes out/hours.csv (one row per cached delivery hour) and out/flow.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
LI = ROOT / "research/scripts/live_impact"
sys.path.insert(0, str(LI))
from analyze import cap_bias, day_cluster_se, deltas, fit_history, live_frame, view  # noqa: E402
from teams import CACHE, flows, team_orders  # noqa: E402

OUT = HERE / "out"
SNAP = Path("/tmp/sfx/snap/pnl.jsonl")


def clean_orders(o: pd.DataFrame) -> pd.DataFrame:
    """crowd.md pitfall: curve steps > 20 MW priced above −89.85 are thermal units, not team orders."""
    art = o.side.isin(["buy", "sell"]) & (o.mw > 20.001) & (o.price > -89.85)
    return o[~art]


def own_fills(path: Path) -> pd.Series:
    """Our signed filled MW per delivery hour (buy +), latest non-voided round per day."""
    by = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            by.setdefault(r["day"], []).append(r)
    rows = {}
    for day, rs in by.items():
        r = max(rs, key=lambda x: x.get("submitted_utc", ""))
        for h in r["hours"]:
            t = pd.Timestamp(f"{day}T{h['hour']}:00", tz="UTC")
            rows[t] = (1.0 if h["side"] == "buy" else -1.0) * float(h.get("filled") or 0.0)
    return pd.Series(rows, name="own_fill")


def build(pnl_path: Path) -> pd.DataFrame:
    beta, _ = fit_history()
    df = live_frame()
    df.index = pd.to_datetime(df.index, utc=True)
    load = view(df)["load"]
    cb = cap_bias()
    own = own_fills(pnl_path)
    out = []
    last_own = own.index.max().strftime("%Y-%m-%d")  # own fills unknown after the log snapshot
    for f in sorted(CACHE.glob("curves_*.json")):
        if f.stem[7:] > last_own:
            continue
        prods = json.loads(f.read_text())["products"]
        idx = pd.to_datetime([p["delivery_start"] for p in prods], utc=True)
        lb = {p["delivery_start"]: float(load.get(t, np.nan)) for p, t in zip(prods, idx)}
        o = clean_orders(team_orders(prods, {k: (0.0 if np.isnan(v) else v) for k, v in lb.items()}, cb))
        fl = flows(prods, o)
        fl.index = pd.to_datetime(fl.delivery_start, utc=True)
        fl["has_outlook"] = [not np.isnan(lb[k]) for k in fl.delivery_start]
        fl["max_team_step"] = [o[(o.delivery_start == k) & o.side.isin(["buy", "sell"])].mw.max() for k in fl.delivery_start]
        out.append(fl)
    tf = pd.concat(out).drop(columns="delivery_start")
    tf["own_fill"] = own.reindex(tf.index).fillna(0.0)
    tf["others_lim"] = tf.buy_filled - tf.sell_filled - tf.own_fill
    tf["others"] = (tf.others_lim + tf.buy_cap_est).where(tf.has_outlook)
    tf = tf.join(df[["day_ahead_price_eur_mwh", "settlement_price_eur_mwh"]], how="left")
    X = deltas(df, df)
    pred = pd.Series(np.c_[np.ones(len(X)), X.values] @ beta, index=df.index)
    tf["spread"] = tf.settlement_price_eur_mwh - tf.day_ahead_price_eur_mwh
    tf["resid"] = tf.spread - pred.reindex(tf.index)
    tf["day"] = tf.index.strftime("%Y-%m-%d")
    tf["hour"] = tf.index.hour
    return tf


def slope(d: pd.DataFrame, y: str, x: str, fe: bool = False) -> tuple[float, float, int, int]:
    d = d.dropna(subset=[y, x])
    yy, xx = d[y].to_numpy(float), d[[x]].to_numpy(float)
    if fe:  # within-day: demean by day
        yy = yy - d.groupby("day")[y].transform("mean").to_numpy()
        xx = xx - d.groupby("day")[x].transform("mean").to_numpy()[:, None]
    A = np.c_[np.ones(len(yy)), xx]
    b = np.linalg.lstsq(A, yy, rcond=None)[0]
    se = day_cluster_se(yy, xx, d.day.to_numpy())
    return float(b[1]), float(se[1]), len(yy), d.day.nunique()


def main() -> None:
    pnl_path = Path(sys.argv[1]) if len(sys.argv) > 1 else SNAP
    tf = build(pnl_path)
    OUT.mkdir(exist_ok=True)
    tf.to_csv(OUT / "hours.csv")
    L = []
    days = sorted(tf.day.unique())
    L.append(f"curve days {days[0]}..{days[-1]} ({len(days)}), with outlook (cap estimate + resid): "
             f"{tf[tf.has_outlook].day.nunique()}; max team step {tf.max_team_step.max():.1f} MW (limit 20 on all days)")
    for c in ["others_lim", "others"]:
        P = tf.pivot_table(index="day", columns="hour", values=c)
        prof = P.mean()
        h1, h2 = P.iloc[: len(P) // 2].mean(), P.iloc[len(P) // 2:].mean()
        odd, even = P.iloc[1::2].mean(), P.iloc[::2].mean()
        L.append(f"\n## {c}: mean {P.stack().mean():+.1f} sd {P.stack().std():.1f} MW, days {len(P)}")
        L.append("hour profile (MW): " + " ".join(f"{h:02d}:{v:+.0f}" for h, v in prof.items()))
        L.append(f"stability: corr(first half, second half) {h1.corr(h2):+.2f}; corr(odd, even days) {odd.corr(even):+.2f}; "
                 f"hour-mean share of var {prof.var() / P.stack().var():.2f}; day-mean share {P.mean(axis=1).var() / P.stack().var():.2f}")
        L.append("first half: " + " ".join(f"{v:+.0f}" for v in h1.values))
        L.append("second half: " + " ".join(f"{v:+.0f}" for v in h2.values))
        # walk-forward: expanding hour mean over days <= D-2
        pr = P.shift(2).expanding().mean()
        j = pd.concat([P.stack().rename("y"), pr.stack().rename("f")], axis=1).dropna()
        base = P.stack().groupby(level=0).mean().shift(2).expanding().mean()  # level-only benchmark
        jb = j.join(base.rename("b"), on="day").dropna()
        r2 = 1 - ((jb.y - jb.f) ** 2).sum() / ((jb.y - jb.b) ** 2).sum()
        L.append(f"F̂ (expanding hour mean ≤ D−2): corr(F̂, F) {j.y.corr(j.f):+.2f}, OOS R² vs level-only {r2:+.2f}, n {len(j)}")
    tf["spread_x"] = tf.spread
    L.append("\n## residual (realised − DA − fundamentals) on crowd flow, cluster-by-day SE, 90% CI")
    for x in ["others", "others_lim", "buy_cap_est", "own_fill"]:
        for fe in (False, True):
            b, se, n, g = slope(tf, "resid", x, fe)
            L.append(f"resid ~ {x:11s} {'day-FE' if fe else 'pooled'}: {b:+.4f} ± {se:.4f}  90% CI [{b - 1.645 * se:+.4f}, {b + 1.645 * se:+.4f}]  n {n} G {g}")
    for name, msk in (("Jan–Feb (< 03-01)", tf.day < "2025-03-01"), ("Mar–May (>= 03-01)", tf.day >= "2025-03-01"),
                      ("since 04-14", tf.day >= "2025-04-14")):
        for x in ["others", "others_lim"]:
            for fe in (False, True):
                b, se, n, g = slope(tf[msk], "resid", x, fe)
                L.append(f"  {name:19s} resid ~ {x:10s} {'day-FE' if fe else 'pooled'}: {b:+.4f} ± {se:.4f}  n {n} G {g}")
    tf["month"] = tf.day.str[:7]
    g = tf.groupby("month").agg(days=("day", "nunique"), others=("others", "mean"), others_lim=("others_lim", "mean"),
                                buy_lim_total=("buy_lim_total", "mean"), sell_total=("sell_total", "mean"),
                                n_buy=("n_buy", "mean"), n_sell=("n_sell", "mean"), max_step=("max_team_step", "median"))
    L.append("\nby month (per-hour means, MW):\n" + g.round(1).to_string())
    for c in ["others", "others_lim"]:
        P = tf.pivot_table(index="month", columns="hour", values=c)
        L.append(f"\n{c} hour profile by month:\n" + P.round(0).to_string())
        L.append(f"corr of each month's profile with Jan: {P.T.corr().iloc[0].round(2).to_dict()}")
    tf["hour_prof"] = tf.groupby("hour").others.transform("mean")
    b, se, n, g = slope(tf, "resid", "hour_prof")
    L.append(f"resid ~ in-sample hour profile of others: {b:+.4f} ± {se:.4f} (n {n}, G {g}) — hour-level identification only")
    md = "\n".join(L)
    (OUT / "flow.md").write_text("```\n" + md + "\n```\n")
    print(md)


if __name__ == "__main__":
    main()
