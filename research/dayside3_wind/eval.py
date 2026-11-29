"""dayside3_wind PnL of the pre-registered candidates (README) on the current bot sizing (β = 0.10, cap 180 / 60).

  nice .venv/bin/python -I research/dayside3_wind/eval.py > research/dayside3_wind/out_eval.txt
Live re-clear: research/deep_audit/r3_OOS/out/hours_base.pkl (2025-07-31..2026-08-29) + late days built here from
data/orders_decode/curves, runs/live/pnl.jsonl (orders stripped) and runs/live/shat_final.jsonl (traded Ŝ, anchor d_hat).
Proxy: pnl_h = q (spread - K q). Read-only, no API.
"""
from __future__ import annotations

import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/deep_audit/r3_OOS"))
from bot import strategy as st  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from prep import strip  # noqa: E402

D = ROOT / "data/dayside3_wind"
K = 0.0195
LO, HI = -500.0, 4000.0
FRESH = pd.Timestamp("2026-08-26", tz="UTC")
assert st.SIZE_BETA == 0.10


def late_records(after: pd.Timestamp):
    logs = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        logs[r["round"]] = r
    sh = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        if r.get("aligned"):
            for p, s, d in zip(r["products"], r["s_hat"], r["d_hat"]):
                sh[pd.Timestamp(p).tz_convert("UTC")] = (s, d)
    real = {}
    for f in glob.glob(str(ROOT / "data/krejzac/days/*.json")):
        x = json.load(open(f))
        for h in x["hours"]:
            if h.get("realised_price_eur_mwh") is not None:
                real[pd.Timestamp(h["delivery_utc"]).tz_convert("UTC")] = h["realised_price_eur_mwh"]
    recs = []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        day = pd.Timestamp(Path(f).stem.split("_")[1], tz="UTC")
        if day <= after:
            continue
        c = json.load(open(f))
        lg = logs.get(c["days"][0]["source_round_id"])
        if not lg:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t.hour < 6 or t not in sh or t not in real:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            Dm = np.asarray(pr["cumulative_demand_mw"], float)
            rows = byh.get(t.hour, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            Sb, Db = strip(p, S, Dm, orders) if orders else (S, Dm)
            recs.append(dict(t=t, p=p, S=Sb, D=Db, d=float(sh[t][1]), s=float(sh[t][0]), real=float(real[t]),
                             net_act=float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows))))
    return recs


def book(s, d, cap):
    if not np.isfinite(s) or s == 0.0:
        return []
    return st.beta_ladder(s, d, cap, 10, LO, HI, rs._base_ladder)


def reclear(recs, svec, cap):
    pnl = np.zeros(len(recs))
    for j, (r, s) in enumerate(zip(recs, svec)):
        bk = book(float(s), float(r["d"]), cap)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        pnl[j] = n * (r["real"] - K * (n - r["net_act"]) - pb)
    return pnl


def proxy(s, spread, cap):
    q = np.sign(s) * np.minimum(cap, 0.10 * np.abs(s) / (2 * K))
    return np.nan_to_num(q * (spread - K * q))


def hac_t(x):
    x = np.asarray(x, float)
    n = len(x)
    if n < 5:
        return np.nan
    L = int(np.floor(4 * (n / 100.0) ** (2 / 9)))
    e = x - x.mean()
    v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


def stats(dd: pd.Series):
    dd = dd.dropna()
    if len(dd) < 5:
        return dict(n=len(dd), mean=np.nan, t=np.nan, ex5=np.nan, h1=np.nan, h2=np.nan, pos=np.nan, months="")
    h = len(dd) // 2
    ex5 = dd.drop(dd.nlargest(5).index)
    mm = dd.groupby(dd.index.strftime("%Y-%m")).mean()
    return dict(n=len(dd), mean=dd.mean(), t=hac_t(dd), ex5=ex5.mean(), h1=hac_t(dd.iloc[:h]), h2=hac_t(dd.iloc[h:]),
                pos=(dd > 0).mean(), months=f"+{(mm > 0).sum()}/-{(mm < 0).sum()}")


def fmt(s):
    return (f"n {s['n']:3d} | {s['mean']:+7.0f} €/d | t {s['t']:+5.2f} | ex5 {s['ex5']:+7.0f} | halves {s['h1']:+5.2f}/{s['h2']:+5.2f} "
            f"| pos {s['pos']:.2f} | months {s['months']}")


def era_of(idx):
    return np.where(idx < pd.Timestamp("2025-01-01", tz="UTC"), "hist",
                    np.where(idx < pd.Timestamp("2025-07-31", tz="UTC"), "live20", "live60"))


def main():
    C = pd.read_parquet(D / "cand.parquet")
    cols = [c for c in C.columns if c.startswith("s_")]
    recs = pickle.load(open(ROOT / "research/deep_audit/r3_OOS/out/hours_base.pkl", "rb"))
    last = max(r["t"] for r in recs).floor("D")
    recs = recs + late_records(last)
    T = pd.DatetimeIndex([r["t"] for r in recs])
    print(f"re-clear hours {len(recs)}, days {T.floor('D').nunique()}, {T.min().date()}..{T.max().date()}, late from {last.date()}")
    # align: re-clear uses the record's own Ŝ as base; candidate = base + (cand - shat) from the frame
    Cr = C.reindex(T)
    base_s = np.array([r["s"] for r in recs])
    chk = np.nanmax(np.abs(Cr.shat.to_numpy() - base_s))
    print(f"max |frame Ŝ - record Ŝ| = {chk:.3g} (n missing frame rows {Cr.shat.isna().sum()})")
    res = {}
    for cap in (180.0, 60.0):
        pb = reclear(recs, base_s, cap)
        res[("base", cap, "rc")] = pd.Series(pb, index=T)
        for c in cols:
            add = np.nan_to_num(Cr[c].to_numpy() - Cr.shat.to_numpy())
            res[(c, cap, "rc")] = pd.Series(reclear(recs, base_s + add, cap), index=T)
        # proxy on full frame
        ok = C.dropna(subset=["shat", "spread"])
        res[("base", cap, "px")] = pd.Series(proxy(ok.shat.to_numpy(), ok.spread.to_numpy(), cap), index=ok.index)
        for c in cols:
            res[(c, cap, "px")] = pd.Series(proxy(ok[c].to_numpy(), ok.spread.to_numpy(), cap), index=ok.index)
    pickle.dump(res, open(D / "eval_res.pkl", "wb"))

    for cap in (180.0, 60.0):
        print(f"\n################ cap {cap:g} (β = 0.10) ################")
        for kind in ("rc", "px"):
            b = res[("base", cap, kind)].groupby(lambda t: t.floor("D")).sum()
            print(f"\n-- base {kind}: " + " | ".join(f"{e} {b[era_of(b.index) == e].mean():+.0f}€/d (n {(era_of(b.index) == e).sum()})"
                                                   for e in ("hist", "live20", "live60")) + f" | fresh {b[b.index >= FRESH].mean():+.0f}")
        for c in cols:
            print(f"\n== {c}")
            for kind in ("px", "rc"):
                b = res[("base", cap, kind)].groupby(lambda t: t.floor("D")).sum()
                x = res[(c, cap, kind)].groupby(lambda t: t.floor("D")).sum()
                dd = (x - b)
                er = era_of(dd.index)
                for e in ("hist", "live20", "live60"):
                    s = dd[er == e]
                    if len(s) > 4:
                        print(f"  {kind} {e:7s} {fmt(stats(s))}")
                s = dd[(dd.index >= FRESH)]
                print(f"  {kind} fresh   {fmt(stats(s))}")
                if kind == "rc":
                    s = dd[(dd.index < FRESH)]
                    print(f"  {kind} pre-fresh60 {fmt(stats(s))}")


if __name__ == "__main__":
    main()
