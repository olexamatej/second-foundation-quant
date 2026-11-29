"""Δ(variant − live) €/day on the 550-day history (data/sf_mayjun/hist.parquet) -> out_hist.txt."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = pd.read_parquet(ROOT / "data/sf_mayjun/hist.parquet")
D["day"] = pd.to_datetime(D["day"])
V = ("solar", "night", "h13off", "k1c30", "s25cfg", "f20")
WIN = {"all 550d": (None, None), "MJ24 05-04..06-30": ("2024-05-04", "2024-06-30"),
       "CT24 03-05..05-03": ("2024-03-05", "2024-05-03"), "2023H2": ("2023-07-01", "2023-12-31"),
       "2024H1": ("2024-01-01", "2024-06-30"), "2024H2": ("2024-07-01", "2024-12-31")}


def st(x):
    x = np.asarray(x, float)
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else np.nan
    ex = np.sort(x)[:-5].mean() if len(x) > 10 else np.nan
    return f"{x.mean():+7.0f} (t {t:+5.2f}) [ex-top5 {ex:+6.0f}] n={len(x)}"


L = [f"live mean {D.live.mean():.0f} €/day over {len(D)} d ({D.day.min():%Y-%m-%d}..{D.day.max():%Y-%m-%d})"]
for v in V:
    L.append(f"\n{v}")
    for w, (a, b) in WIN.items():
        m = pd.Series(True, index=D.index)
        if a:
            m = (D.day >= a) & (D.day <= b)
        L.append(f"  {w:20s} {st((D[v] - D.live)[m])}")
    mo = (D[v] - D.live).groupby(D.day.dt.to_period("M")).sum()
    L.append(f"  months +{(mo > 0).sum()}/{len(mo)}; worst {mo.idxmin()} {mo.min():+.0f}; best {mo.idxmax()} {mo.max():+.0f}")
    H = np.stack(D[v + "_h"].map(np.asarray)) - np.stack(D["live_h"].map(np.asarray))
    for nm, hs in (("00-05", range(0, 6)), ("06-08", range(6, 9)), ("09-15", range(9, 16)), ("16-23", range(16, 24))):
        L.append(f"  hours {nm}: {st(H[:, list(hs)].sum(1))}")
txt = "\n".join(L)
(Path(__file__).parent / "out_hist.txt").write_text(txt + "\n")
print(txt)
