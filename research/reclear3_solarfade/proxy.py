"""Linear proxy of the solar anomaly fade (same formula as research/opp180_ourpnl/solar_tilt.py) on r2 + the full r3 CSV.
standalone: c*(y + K*q) - K*c^2 (own logged impact removed); paired: (q+c)*(y - K*c) - q*y (increment on realised book).
  .venv/bin/python -I research/reclear3_solarfade/proxy.py > research/reclear3_solarfade/out_proxy.txt
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
cols = ["delivery_utc", "market.spread_eur_mwh", "team.net_energy_mwh", "forecasts.solar.forecasters_mw"]
r2 = pd.concat([pd.read_csv(f, low_memory=False, usecols=cols) for f in sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv")))])
r3 = pd.read_csv("/tmp/sf_r3x/data/r3.csv", low_memory=False, usecols=cols)
x = pd.concat([r2, r3])
d = pd.DataFrame({"t": pd.to_datetime(x.delivery_utc, utc=True), "y": x["market.spread_eur_mwh"], "q": x["team.net_energy_mwh"],
                  "sfc": [np.mean(json.loads(v)) if isinstance(v, str) else np.nan for v in x["forecasts.solar.forecasters_mw"]]})
d = d.drop_duplicates("t", keep="last").sort_values("t")
d["day"], d["h"] = d.t.dt.floor("D").dt.tz_localize(None), d.t.dt.hour
S = d.pivot_table(index="day", columns="h", values="sfc").asfreq("D")   # forecasts known at gate, also for unsettled days
dev = (S - S.shift(2).rolling(14, min_periods=7).mean()).stack().rename("dev")
d = d.join(dev, on=["day", "h"]).dropna(subset=["y"])
d["q"] = d.q.fillna(0.0)
print(f"settled {d.t.min()} .. {d.t.max()}")
P = {"r2 60MW 07-31..11-22": ("2025-07-31", "2026-11-22"), "r3 11-23..04-04": ("2026-11-23", "2027-04-04"),
     "r3 04-05..06-30": ("2027-04-05", "2027-06-30"), "r3 OOS 07-01..": ("2027-07-01", "2099"),
     "r3 04-05..07-30 (re-clear window)": ("2027-04-05", "2027-07-30"), "r3 all": ("2026-11-23", "2099")}


def st(s):
    t = s.mean() / s.std(ddof=1) * np.sqrt(len(s))
    return f"{s.mean():+7,.0f} t{t:+5.2f} ex5{s.sort_values().iloc[:-5].mean():+7,.0f} worst{s.min():+8,.0f} n{len(s)}"


for G in (10, 5):
    c = np.nan_to_num(np.where(d.h.between(6, 19), (-G * d.dev / 1000).clip(-40, 40), 0.0))
    for K in (0.0195, 0.03):
        sa = pd.Series(c * (d.y + K * d.q) - K * c ** 2, index=d.index).groupby(d.day).sum()
        pa = pd.Series((d.q + c) * (d.y - K * c) - d.q * d.y, index=d.index).groupby(d.day).sum()
        print(f"\n== G {G} MW/GW, clip 40, K {K}")
        for n, (a, b) in P.items():
            m = (sa.index >= a) & (sa.index <= b)
            print(f"  {n:34s} standalone {st(sa[m])} | paired {st(pa[m])}")
        if K == 0.0195:
            mo = pa[pa.index >= "2026-11-23"]
            print("  r3 by month (paired):", " ".join(f"{k}:{v:+,.0f}" for k, v in mo.groupby(mo.index.to_period('M')).mean().items()))
