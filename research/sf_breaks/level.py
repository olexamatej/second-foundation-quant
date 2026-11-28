"""Level vs shape split of Ŝ skill, and a quick hour-wise drift test. Reads frame.parquet from breaks.py."""
from pathlib import Path
import numpy as np, pandas as pd
D = pd.read_parquet(Path(__file__).with_name("frame.parquet")).dropna(subset=["S_log"])
D["day"] = D.index.floor("D")
dm = D.groupby("day")[["y", "S_log"]].transform("mean")
rows = []
for mo, x in D.groupby("mon"):
    i = x.index; a = dm.loc[i]
    dd = x.groupby("day")[["y", "S_log"]].mean()
    rows.append({"mon": mo, "P(y<0)": (x.y < 0).mean(), "hit_alwaysneg": (x.y < 0).mean(),
                 "hit": (np.sign(x.S_log) == np.sign(x.y)).mean(),
                 "corr_daymean": np.corrcoef(dd.y, dd.S_log)[0, 1] if len(dd) > 3 else np.nan,
                 "corr_within": np.corrcoef(x.y - a.y, x.S_log - a.S_log)[0, 1]})
print(pd.DataFrame(rows).round(3).to_string(index=False))
# hour-wise drift: shift_h(D) = EWMA_hl10 of (y−Ŝ) at hour h over days ≤ D−2, k=0.5
D["r"] = D.y - D.S_log
P = D.pivot_table(index="day", columns="hr", values="r")
ew = P.ewm(halflife=10, min_periods=5).mean().shift(2)
for k in (0.5, 1.0):
    S2 = D.S_log + k * ew.stack().reindex(pd.MultiIndex.from_arrays([D.day, D.hr])).to_numpy()
    q = np.sign(S2) * np.minimum(60, np.abs(S2) / 0.039); q0 = np.sign(D.S_log) * np.minimum(60, np.abs(D.S_log) / 0.039)
    p = q * D.y - 0.02 * q * q; p0 = q0 * D.y - 0.02 * q0 * q0
    d = (p - p0).fillna(0).groupby(D.day).sum()
    for lab, sel in (("Apr-Jun", (D.mon >= "04") & (D.mon <= "06")), ("Jul-Oct", D.mon >= "07")):
        z = S2[sel].notna()
        dd = d[d.index.isin(D.day[sel])]
        print(f"k {k} {lab}: hit {(np.sign(S2[sel][z]) == np.sign(D.y[sel][z])).mean():.3f} vs {(np.sign(D.S_log[sel][z]) == np.sign(D.y[sel][z])).mean():.3f}"
              f"  proxyΔ {dd.sum()/1e3:+.0f}k t {dd.mean()/(dd.std()/np.sqrt(len(dd))):+.2f}")
