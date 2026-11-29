"""Linear-proxy check of night jump 40 -> 60 (day 80) and day 80 vs 60/100/120 on the 2023-24 archive, r1, r2 and the
fresh r3 (/tmp/sf_r3x/data/r3.csv, settled rows). Same book and score as research/opp180_jump/eval.py:
  day q = clip(0.641*S + 2*shape14 + j*z*w(h), +-180), night q = clip(n*z, +-180); pnl = q*(y + K*q_us - K*q).
S: /tmp/rc3_nightjump/base.parquet (r2 + r3, pre-tilt), 0 on archive/r1. The night step does not depend on S.
  .venv/bin/python -I research/reclear3_nightjump/proxy.py > research/reclear3_nightjump/out_proxy.txt
"""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)


def vm_csv(fs):
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    if "realised_available" in df:
        df = df[df.realised_available.astype(str).isin(["1", "True", "true"])]
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": df["market.spread_eur_mwh"].astype(float),
                         "wmean": W.mean(1), "q_us": df["team.net_energy_mwh"].astype(float).fillna(0.0)})


m = pd.concat([ev.load_archive(), vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))),
               vm_csv(["/tmp/sf_r3x/data/r3.csv"])], ignore_index=True)
m = m.dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
key = m.set_index(["day", "h"]).wmean
z = {}
for d in m.day.unique():
    prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
    a, b = key.get((d, 0)), key.get((prev, 23))
    z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
m["z"] = m.day.map(z)
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
              else 0.0 for d, h in zip(m.day, m.h)]
B = pd.read_parquet("/tmp/rc3_nightjump/base.parquet")[["t", "S"]].drop_duplicates("t", keep="last")
m = m.merge(B, on="t", how="left"); m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
m = m[m.day.isin(ok[ok].index)].reset_index(drop=True)
print(f"days {m.day.nunique()}: {m.day.min()}..{m.day.max()}")

PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("r3 ..04-04", "2026-11-23", "2027-04-05"),
       ("r3 04-05..", "2027-04-05", "9999"), ("r3 OOS 07-01..", "2027-07-01", "9999"),
       ("HIST arch+r1+r2", "2023-01-01", "2026-11-23"), ("R3 all", "2026-11-23", "9999"),
       ("ALL", "2023-01-01", "9999")]
STEPS = [((80, 60), (80, 40)), ((80, 80), (80, 40)), ((60, 40), (80, 40)), ((100, 40), (80, 40)), ((120, 40), (80, 40)),
         ((60, 60), (80, 60)), ((100, 60), (80, 60))]
for K in (0.0195, 0.03):
    print(f"\n===== K {K}")
    for (c1, c0) in STEPS:
        d = ev.day_pnl(m, ev.book(m, *c1), K) - ev.day_pnl(m, ev.book(m, *c0), K)
        print(f"--- {c1[0]}/{c1[1]} - {c0[0]}/{c0[1]}")
        for p, a, b in PER:
            x = d[(d.index >= a) & (d.index < b)]
            s = ev.stat(x)
            mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
            line = f"  {p:16s} n{s['n']:4d} {ev.fmt(s)}"
            if p.startswith("r3 04") or p.startswith("r3 OOS"):
                line += " | " + " ".join(f"{q.month:02d}:{v:+.0f}" for q, v in mo.items())
            print(line)
