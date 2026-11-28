"""Reconstruct the v2rd bias each v2rd/v2rb day would have used (dhat cache × logged DA), and side edge stats."""
from pathlib import Path
import json, numpy as np, pandas as pd
H = Path(__file__).resolve().parent; R = H.parents[2]
df = pd.read_csv(H / "fills_hourly.csv", parse_dates=["delivery_utc"])
rows = [json.loads(l) for l in open(R / "runs/live/v2rd_dhat.jsonl")]
dh = pd.DataFrame(rows); dh["t"] = pd.to_datetime(dh.delivery_utc, utc=True); dh["w"] = pd.to_datetime(dh.written_utc, utc=True)
da = df.set_index("delivery_utc").da
for day in sorted(df[df.ver.isin(["v2rd", "v2rb"])].day.unique()):
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    sub = dh[(dh.t >= gate - pd.Timedelta(days=7)) & (dh.t + pd.Timedelta(hours=1) <= gate)].drop_duplicates("t", keep="last")
    x = sub.t.map(da) - sub.d_hat
    x = x.dropna()
    real = df[df.day == day]; s = real.da - real.d_hat
    print(day, f"bias≈{x.mean():+.1f} n={len(x)} (src {sub.source.fillna('live').value_counts().to_dict()})  realised DA−D̂ that day {s.mean():+.1f}")
df["edge"] = df.sgn * (df.realised - df.da)
print("\nmean edge EUR/MWh (if filled) by ver×side, t-stat by day-clustered sums")
for (v, s), g in df.groupby(["ver", "side"]):
    d = g.groupby("day").pot.sum()
    print(f"{v:5s} {s:4s} n={len(g):4d} edge={g.edge.mean():+6.1f} hit={(g.edge>0).mean():.2f}  pot/day={d.mean():+8.0f} sd/day={d.std():7.0f}")
print("\nper-day realised pnl by ver", df.groupby(["ver", "day"]).pnl.sum().groupby("ver").agg(["mean", "std", "count"]).round(0))
