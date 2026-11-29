"""Linear proxy of the pre-registered candidates as increments on the realised book.
  paired increment per hour: (q + d)(y - K d) - q y   (q = our realised net; archive q = 0, no clipping to era caps)
History = 2023-24 archive + r1 + r2; live proxy = r3 by window; OOS = 07-01..latest (split 07-01..09-21 / 09-22..latest).

  .venv/bin/python -I research/sell_leaders/proxy.py > research/sell_leaders/out_proxy.txt
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import cands  # noqa: E402

h = pd.read_parquet(ROOT / "data/sell_leaders/hourly.parquet").dropna(subset=["y"]).reset_index(drop=True)
C, p, pbar = cands.build(h)
C.assign(t=h.t, day=h.day, h=h.h).to_parquet(ROOT / "data/sell_leaders/cands_hourly.parquet")
d = cands.day_table(h)
ok = p.notna() & d.sell.notna()
print(f"settled hours {h.t.min()} .. {h.t.max()}")
print(f"wf sell-prob: first day {p.dropna().index.min().date()}, mean |MW| of candidates 06-23:",
      {k: round(C.loc[h.h.between(6, 23), k].abs().mean(), 1) for k in C})


def auc(x, lab):
    r = pd.Series(x).rank().values; n1 = lab.sum(); n0 = len(lab) - n1
    return (r[lab == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


for a, b in (("2024-01-01", "2024-12-31"), ("2025-01-01", "2026-11-22"), ("2026-11-23", "2027-06-30"), ("2027-07-01", "2027-09-21"),
             ("2027-09-22", "2099"), ("2027-07-01", "2099")):
    m = ok & (d.index >= a) & (d.index <= b)
    print(f"  S4 OOS AUC {a}..{b}: {auc(p[m].values, d.sell[m].values):.3f} (n {m.sum()})")

W = {"arch 2023-24": ("2023-01-01", "2024-12-31"), "r1 20MW": ("2025-01-01", "2025-07-30"), "r2 60MW": ("2025-07-31", "2026-11-22"),
     "HIST (arch+r1+r2)": ("2023-01-01", "2026-11-22"),
     "r3 11-23..04-04": ("2026-11-23", "2027-04-04"), "r3 04-05..06-30": ("2027-04-05", "2027-06-30"),
     "r3 May-Jun": ("2027-05-01", "2027-06-30"), "OOS 07-01..09-21": ("2027-07-01", "2027-09-21"),
     "OOS 09-22..latest": ("2027-09-22", "2099"), "OOS 07-01..latest": ("2027-07-01", "2099"), "r3 ALL": ("2026-11-23", "2099")}
sell = d.sell.copy(); sell.index = sell.index.strftime("%Y-%m-%d")


def st(s):
    s = s.dropna(); t = s.mean() / s.std(ddof=1) * np.sqrt(len(s))
    return f"{s.mean():+7,.0f} t{t:+5.2f} ex5{s.sort_values().iloc[:-5].mean():+7,.0f} n{len(s):4d}"


res = []
for K in (0.0195, 0.03):
    print(f"\n===== K {K}: paired increment EUR/day (t, ex-top-5)")
    for c in C:
        dd = C[c].to_numpy()
        inc = pd.Series((h.q + dd) * (h.y - K * dd) - h.q * h.y).groupby(h.day).sum()
        print(f"-- {c}")
        for n, (a, b) in W.items():
            x = inc[(inc.index >= a) & (inc.index <= b)]
            sx, nx = x[sell.reindex(x.index) == 1], x[sell.reindex(x.index) == 0]
            print(f"   {n:20s} {st(x)} | sell days {sx.mean():+8,.0f} (n{len(sx)}) other {nx.mean():+7,.0f}")
            res.append(dict(K=K, cand=c, win=n, mean=x.mean(), t=x.mean() / x.std(ddof=1) * np.sqrt(len(x)),
                            ex5=x.sort_values().iloc[:-5].mean(), n=len(x)))
        if K == 0.0195:
            r3 = inc[inc.index >= "2026-11-23"]
            print("   r3 by month:", " ".join(f"{k}:{v:+,.0f}" for k, v in r3.groupby(r3.index.str[:7]).mean().items()))
pd.DataFrame(res).to_csv(HERE / "out_proxy.csv", index=False, float_format="%.3f")
