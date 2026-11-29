"""Linear-proxy score of the pre-registered regime-state grid as an increment over the master proxy book.
Book (= research/reclear3_nightjump/proxy.py, master 80/40): day q = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180),
night q = clip(40*z, +-180). pnl_h = q*(y + K*q_us - K*q) (own logged impact removed).
Actions on flagged day D (all 24 h, applied to the book q before the clip):
  A1 longcut  q -> 0.5*q where q > 0 on sell-flag days
  A2 selltilt q -> q - 20 on sell-flag days
  A3 sym      q -> q - 20 on sell-flag days, q + 20 on buy-flag days (both flags on: no change)
Also reported (not candidates): ORACLE versions using the realised day label, as an upper bound.
  .venv/bin/python -I research/sell_regime/eval_proxy.py > research/sell_regime/out_proxy.txt
"""
import sys; sys.path.insert(0, "/home/dev/projects/personal/second-foundation-quant/research/sell_regime")
import numpy as np, pandas as pd
import common as C

ev = C.ev
m = C.hourly()
ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
m = m[m.day.isin(ok[ok].index)].reset_index(drop=True)
G = pd.read_parquet(C.TMP / "flags.parquet"); G.index = G.index.strftime("%Y-%m-%d")
print(f"proxy days {m.day.nunique()}: {m.day.min()}..{m.day.max()}")

base = ev.book(m, 80, 40)
day = m.day.to_numpy()


def flag(col):
    return G[col].reindex(day).fillna(False).astype(bool).to_numpy()


def act(a, fs, fb):
    q = base.copy()
    if a == "A1":
        q = np.where(fs & (q > 0), 0.5 * q, q)
    elif a == "A2":
        q = np.where(fs, q - 20, q)
    elif a == "A3":
        q = q + np.where(fs & ~fb, -20, 0) + np.where(fb & ~fs, 20, 0)
    return np.clip(q, -180, 180)


lab = G.r.reindex(day).to_numpy()
CANDS = {f"{s}-{a}": (a, flag(f"{s}_sell"), flag(f"{s}_buy")) for s in ("S1", "S2", "S3", "S4") for a in ("A1", "A2", "A3")}
CANDS["ORACLE-A1"] = ("A1", lab <= -0.8, lab >= 0.8)
CANDS["ORACLE-A3"] = ("A3", lab <= -0.8, lab >= 0.8)
PER = C.PER
res = {}
for K in (0.0195, 0.03):
    b0 = ev.day_pnl(m, base, K)
    print(f"\n===== K {K}   base book: " + " | ".join(
        f"{p} {b0[(b0.index >= a) & (b0.index < b)].mean():+.0f}" for p, a, b in PER if p in ("HIST arch+r1+r2", "R3 all")))
    for nm, (a, fs, fb) in CANDS.items():
        d = ev.day_pnl(m, act(a, fs, fb), K) - b0
        print(f"--- {nm}")
        for p, s0, s1 in PER:
            x = d[(d.index >= s0) & (d.index < s1)]
            s = ev.stat(x); res[(K, nm, p)] = s
            line = f"  {p:20s} n{s['n']:4d} {ev.fmt(s)}"
            if p.startswith("r3 04") or p.startswith("r3 OOS") or p.startswith("r3 fresh"):
                mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
                line += " | " + " ".join(f"{q.month:02d}:{v:+.0f}" for q, v in mo.items())
            print(line)
        # on realised sell days only (how much of the -12.5k/d leak does it address), R3 04-05..06-30
        sd = pd.Series(lab, index=day).groupby(level=0).first()
        x = d[(d.index >= "2027-04-05") & (d.index < "2027-07-01")]
        print(f"  [r3 04-05..06-30 by realised label] sell {x[sd.reindex(x.index) <= -0.8].mean():+.0f} "
              f"buy {x[sd.reindex(x.index) >= 0.8].mean():+.0f} mixed {x[sd.reindex(x.index).abs() < 0.8].mean():+.0f}")
pd.to_pickle(res, C.TMP / "proxy_res.pkl")
