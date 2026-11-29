"""Paired Δ tables and tier verdicts for B0..B4.  .venv/bin/python research/dayside_bias/report.py > research/dayside_bias/out_eval.txt"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
H = pd.read_parquet(ROOT / "data/dayside_bias/hist.parquet")
L = pd.read_parquet(ROOT / "data/dayside_bias/live.parquet")
V = ("B0const", "B1dhat3", "B2nl3", "B3hour4", "B4short2")


def tt(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def stats(day, d):
    d = pd.Series(np.asarray(d, float), index=pd.Index(day))
    m = d.groupby(d.index.str[:7]).mean()
    n2 = len(d) // 2
    yrs = d.groupby(d.index.str[:4]).mean()
    return dict(mean=d.mean(), t=tt(d), ex5=d.drop(d.nlargest(5).index).mean(), mpos=int((m > 0).sum()), mneg=int((m < 0).sum()),
                h1=tt(d.iloc[:n2]), h2=tt(d.iloc[n2:]), yrs=" ".join(f"{y}:{v:+.0f}" for y, v in yrs.items()))


def line(name, s):
    return (f"  {name:10s} Δ {s['mean']:+7.0f} €/d t {s['t']:+5.2f} ex5 {s['ex5']:+7.0f} months +{s['mpos']}/−{s['mneg']}"
            f" halves t {s['h1']:+.2f}/{s['h2']:+.2f} | {s['yrs']}")


print(f"history n {len(H)} {H.day.min()}..{H.day.max()} base re-clear {H.base.mean():+.0f} €/d, fixed-price {H.base_fp.mean():+.0f}")
print(f"live    n {len(L)} {L.day.min()}..{L.day.max()} base re-clear {L.base.mean():+.0f} €/d (orders-removed days {int((L.src == 'orders').sum())})")
rows = []
for v in V:
    sh_ = stats(H.day, H[v] - H.base)
    sf = stats(H.day, H[v + "_fp"] - H.base_fp)
    sl = stats(L.day, L[v] - L.base)
    print(f"\n{v}")
    print(line("hist rc", sh_)); print(line("hist fp", sf)); print(line("live rc", sl))
    z = (sh_["t"] + sl["t"]) / np.sqrt(2)
    same = np.sign(sh_["mean"]) == np.sign(sl["mean"])
    worst_half = min(sh_["h1"], sh_["h2"], sl["h1"], sl["h2"])
    tierA = sh_["t"] >= 2 and sl["mean"] >= 0 and sh_["ex5"] > 0 and sl["ex5"] > 0
    tierB = same and z >= 2 and worst_half >= -1
    print(f"  z {z:+.2f} same_sign {same} worst_half_t {worst_half:+.2f} -> {'Tier A PASS' if tierA else 'Tier B PASS' if tierB else 'FAIL'}")
    rows.append(dict(v=v, t_hist=sh_["t"], t_live=sl["t"], d_live=sl["mean"], ex5_live=sl["ex5"], z=z, A=tierA, B=tierB))
print("\n", pd.DataFrame(rows).round(2).to_string(index=False))
