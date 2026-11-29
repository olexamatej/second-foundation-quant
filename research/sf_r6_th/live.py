"""Live re-clear: Ŝ_live + (γ−1)·thermal vs live H13 on the live base curves (sf_r5_nh/out/hours_base.pkl).
Run: .venv/bin/python -I research/sf_r6_th/live.py > research/sf_r6_th/out_live.txt
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

NH = ROOT / "research/sf_r5_nh/out"
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)
recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
T = pd.DatetimeIndex([r["t"] for r in recs])
S = np.array([r["s"] for r in recs])
sh = pd.read_parquet(NH / "shat_full.parquet").set_index("delivery_utc")
th = sh.thermal.reindex(T).fillna(0.0).to_numpy()
assert np.allclose(sh.s_final.reindex(T).to_numpy(), S)
rs.WEAK_S, rs.WEAK_OFF = 13.0, 10.0
print(f"hours {len(recs)} days {len(set(T.floor('D')))} {T.min().date()}..{T.max().date()}; thermal!=0 hours {(th != 0).sum()}")

# placebo: thermal vector shifted +14 days (moved onto other days, same hours)
thp = sh.thermal.copy(); thp.index = thp.index + pd.Timedelta(days=14)
thp = thp.reindex(T).fillna(0.0).to_numpy().copy()
thp[th != 0] = 0.0  # placebo only on non-event hours
print(f"placebo hours {(thp != 0).sum()}")


def run(sv):
    out = np.zeros((len(recs), len(KS)))
    for j, (r, s) in enumerate(zip(recs, sv)):
        if not np.isfinite(s) or s == 0:
            continue
        bk = rs.ladder(float(s), r["d"], 60.0, 10, LO, HI)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        for i, k in enumerate(KS):
            out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    return pd.DataFrame(out, index=T, columns=[f"K{k}" for k in KS])


def daily(x):
    return x.groupby(x.index.floor("D")).sum()


def st(d):
    n = len(d)
    t = d.mean() / d.std(ddof=1) * np.sqrt(n) if d.std() > 0 else np.nan
    ex5 = d.drop(d.nlargest(5).index)
    mo = d.groupby(d.index.strftime("%Y-%m")).sum()
    return (f"{d.mean():+7.1f}/d t {t:+5.2f} tot {d.sum()/1e3:+6.1f}k ex5 {ex5.sum()/1e3:+6.1f}k (t {ex5.mean()/ex5.std(ddof=1)*np.sqrt(len(ex5)):+5.2f})"
            f" mo +{(mo > 0).sum()}/−{(mo < 0).sum()} nz {(d != 0).sum()}")


base = run(S)
bd = {c: daily(base[c]) for c in base}
print("baseline H13:", {c: f"{bd[c].mean():+.0f}/d" for c in bd})
ev_days = pd.DatetimeIndex(sorted(set(T[th != 0].floor("D"))))
# distinct events: consecutive event days (gap <= 1 d) merged
ev = (pd.Series(ev_days).diff().dt.days.fillna(9) > 1).cumsum()
print(f"event days {len(ev_days)}, distinct events {ev.max()}")
HALF = pd.Timestamp("2025-12-16", tz="UTC")
rows = []
for name, vec in [("g1.25", S + 0.25 * th), ("g1.5", S + 0.5 * th), ("g2.0", S + 1.0 * th),
                  ("g0 (thermal off)", S - th), ("placebo g1.5", S + 0.5 * thp), ("placebo g2.0", S + 1.0 * thp)]:
    dh = run(vec) - base
    flips = (np.sign(vec) != np.sign(S)).sum()
    print(f"\n=== {name}: flipped hours {flips}, changed |Ŝ| hours {(vec != S).sum()} ===")
    for c in dh:
        d = daily(dh[c])
        print(f"  {c:7s} all {st(d)}")
        if c == "K0.02":
            print(f"  {'':7s} H1<12-16 {st(d[d.index < HALF])}")
            print(f"  {'':7s} H2>=12-16 {st(d[d.index >= HALF])}")
            print(f"  {'':7s} event days only: {st(d.reindex(ev_days))}; off-event |Δ| max {d.drop(ev_days, errors='ignore').abs().max():.2f}")
            print(f"  {'':7s} monthly: " + " ".join(f"{m}:{v/1e3:+.1f}k" for m, v in d.groupby(d.index.strftime('%y-%m')).sum().items() if v != 0))
            top = d.reindex(ev_days).sort_values()
            print(f"  {'':7s} worst/best days: " + ", ".join(f"{i.date()} {v/1e3:+.1f}k" for i, v in pd.concat([top.head(3), top.tail(3)]).items()))
            rows.append(dict(var=name, mean=d.mean(), t=d.mean() / d.std(ddof=1) * np.sqrt(len(d))))
        d.to_frame("d").to_parquet(OUT / f"live_{name.split()[0]}_{c}.parquet") if not name.startswith("placebo") else None
# spread on event hours vs Ŝ (context: is the increment under-weighted?)
spr = sh.spread.reindex(T).to_numpy()
m = th != 0
print(f"\nevent hours: mean spread {np.nanmean(spr[m]):+.2f}, mean Ŝ {S[m].mean():+.2f}, mean thermal {th[m].mean():+.2f}, "
      f"share Ŝ>0 {(S[m] > 0).mean():.2f}, share spread>0 {(spr[m] > 0).mean():.2f}, share |Ŝ|<13 {(np.abs(S[m]) < 13).mean():.2f}")
