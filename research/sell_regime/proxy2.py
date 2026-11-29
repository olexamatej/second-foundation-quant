"""v2 linear-proxy score of the frozen regime grid (S1..S4 x A1..A3, v1 d16d691) + pre-registered S5 (A1, A2), as an
increment over the master book.
  HIST (archive, r1, r2): model book q0 = ev.book(m, 80, 40) (0.641*S + 2*shape14 + 80*z*w, night 40*z, clip 180).
  R3: q0 = our actual filled net q_us (the real live book; from 09-11 the current master 2a9c2b4 ew5-nel-8-44 a0.60).
      Side check R3-MODEL: the model book on r3 days with S (to 09-14).
  pnl_h = q*(y + K*q_us - K*q) (own logged impact removed, candidate impact re-added), K 0.0195 and 0.03.
Actions on flagged day D, all 24 h: A1 q -> 0.5q where q>0 (sell flag); A2 q - 20 (sell flag); A3 -20 sell / +20 buy.
  .venv/bin/python -I research/sell_regime/proxy2.py > research/sell_regime/out_proxy2.txt
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common2 as C

ev = C.ev
m = C.hourly()
m = m[m.groupby("day").z.transform(lambda s: np.isfinite(s.iloc[0]))].reset_index(drop=True)
G = pd.read_parquet(C.TMP / "flags.parquet"); G.index = G.index.strftime("%Y-%m-%d")
day = m.day.to_numpy(); r3 = day >= C.R3
base_model = ev.book(m, 80, 40)
base = np.where(r3, m.q_us.to_numpy(), base_model)
hasS_day = m.groupby("day").hasS.transform("mean").to_numpy() > 0.5
print(f"proxy days {m.day.nunique()}: {m.day.min()}..{m.day.max()}; r3 days {m[r3].day.nunique()};"
      f" r3 days with S (model side check) {m[r3 & hasS_day].day.nunique()}")


def flag(col):
    return G[col].reindex(day).fillna(False).astype(bool).to_numpy()


def act(q, a, fs, fb):
    if a == "A1":
        q = np.where(fs & (q > 0), 0.5 * q, q)
    elif a == "A2":
        q = np.where(fs, q - 20, q)
    elif a == "A3":
        q = q + np.where(fs & ~fb, -20, 0) + np.where(fb & ~fs, 20, 0)
    return np.clip(q, -180, 180)


lab = G.r.reindex(day).to_numpy()
CANDS = {f"{s}-{a}": (a, flag(f"{s}_sell"), flag(f"{s}_buy")) for s in ("S1", "S2", "S3", "S4") for a in ("A1", "A2", "A3")}
CANDS.update({f"S5-{a}": (a, flag("S5_sell"), flag("S5_buy")) for a in ("A1", "A2")})
CANDS["ORACLE-A1"] = ("A1", lab <= -0.8, lab >= 0.8)
CANDS["ORACLE-A3"] = ("A3", lab <= -0.8, lab >= 0.8)
lab_d = pd.Series(lab, index=day).groupby(level=0).first()
rows = []
for K in (0.0195, 0.03):
    b0 = ev.day_pnl(m, base, K)
    b0m = ev.day_pnl(m, base_model, K)
    print(f"\n===== K {K}   base: " + " | ".join(f"{p} {b0[(b0.index >= a) & (b0.index < b)].mean():+.0f}" for p, a, b in C.PER))
    for nm, (a, fs, fb) in CANDS.items():
        d = ev.day_pnl(m, act(base, a, fs, fb), K) - b0
        dm = ev.day_pnl(m, act(base_model, a, fs, fb), K) - b0m
        print(f"--- {nm}")
        for p, s0, s1 in C.PER:
            x = d[(d.index >= s0) & (d.index < s1)]
            s = ev.stat(x); rows.append(dict(K=K, cand=nm, per=p, **s))
            line = f"  {p:24s} n{s['n']:4d} {ev.fmt(s)}"
            if p.startswith("R3 OOS") or p.startswith("R3 UNSEEN"):
                mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
                line += " | " + " ".join(f"{q.month:02d}:{v:+.0f}" for q, v in mo.items())
            print(line)
        x = dm[(dm.index >= C.R3) & (dm.index < C.SEEN_END) & dm.index.isin(m[hasS_day].day.unique())]
        s = ev.stat(x); rows.append(dict(K=K, cand=nm, per="R3-MODEL ..09-14", **s))
        print(f"  {'R3-MODEL ..09-14 (side)':24s} n{s['n']:4d} {ev.fmt(s)}")
        x = d[d.index >= C.R3]; lb = lab_d.reindex(x.index)
        print(f"  [R3 live book, by realised label] sell {x[lb <= -0.8].mean():+.0f} buy {x[lb >= 0.8].mean():+.0f}"
              f" mixed {x[lb.abs() < 0.8].mean():+.0f}")
pd.DataFrame(rows).to_csv(C.TMP / "proxy2.csv", index=False)
