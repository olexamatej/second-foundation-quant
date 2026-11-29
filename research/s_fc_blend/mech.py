"""Mechanism: MAE of each blend vs da_view against realised, and da_weights stability."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np, pandas as pd, fcb
d = pd.concat([fcb.load(f"/tmp/sfk/fcb_dl/{f}.csv") for f in ["r2a", "r2b", "r3_2026-11-23", "r3_2027-04-01", "r3_2028"]] + [fcb.load("/tmp/sfk/cmp/r3live.csv")], ignore_index=True).sort_values("t").drop_duplicates("t").reset_index(drop=True)
for x in fcb.TECH:
    b14 = fcb.blend(d, x, 14, True, False); b7 = fcb.blend(d, x, 7, True, True); b28 = fcb.blend(d, x, 28, False, False)
    for lab, a, z in [("S26", "2026-05-06", "2026-10-01"), ("S27", "2027-04-01", "2027-10-01"), ("2028", "2028-04-20", "2028-05-29")]:
        m = ((d.day >= a) & (d.day < z)).values & ~np.isnan(b14) & ~np.isnan(b7) & d[f"{x}_r"].notna().values
        if x == "solar": m &= d[f"{x}_dav"].values > 300
        r = d[f"{x}_r"].values[m]; e = lambda v: np.mean(np.abs(v[m] - r))
        print(f"{x:5s} {lab}: MAE dav {e(d[f'{x}_dav'].values):6.0f} | B14h {e(b14):6.0f} | BEST7h {e(b7):6.0f} | B28 {e(b28):6.0f} | equal {e(d[[f'{x}_f{i}' for i in range(4)]].mean(1).values):6.0f}")
