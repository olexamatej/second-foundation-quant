"""Live proxy test of the tilt candidates (sizing as sf60_refit/vs_live.py): q = sgn·min(60,|Ŝ'|/0.039),
pnl = q·spread − 0.02q², Ŝ' = live ON Ŝ (+drift +thermal, sf_r3) + tilt. Paired Δ vs base per complete day.
Windows: train 25-01..07-30 (param choice together with history), P1 07-31..10-31, P2 11-01..latest.
Usage: live_proxy.py [variants...]  -> prints table, writes live_daily.csv"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np, pandas as pd
from q1data import shat, spreads, proxy_q
from feat import day_feats, live_hourly, standardized, tilt

V = sys.argv[1:] or ["ld2", "ld4", "ld-2", "ld-4", "nl2", "nl4", "nl-2", "nl-4", "we2", "we4", "we-2", "we-4"]
S = spreads().spread; SH, _ = shat()
ix = S.index.intersection(SH.index)
full = ix.floor("D").value_counts(); ix = ix[ix.floor("D").isin(full[full == 24].index)].sort_values()
D = standardized(day_feats(live_hourly()))
days = ix.floor("D")


def pnl(v):
    s = SH[ix].to_numpy() + tilt(v, days, D); q = proxy_q(s)
    return pd.Series(q * S[ix].to_numpy() - 0.02 * q * q, index=ix).groupby(days).sum()


base = pnl("base"); R = {"base": base}
W = {"all": ("2025-01-01", "2027"), "train 01..07-30": ("2025-01-01", "2025-07-30"),
     "P1 07-31..10-31": ("2025-07-31", "2025-10-31"), "P2 11-01..": ("2025-11-01", "2027")}
rows = []
for v in V:
    d = pnl(v) - base; R[v] = d + base
    for w, (a, b) in W.items():
        x = d[(d.index >= pd.Timestamp(a, tz="UTC")) & (d.index <= pd.Timestamp(b, tz="UTC"))]
        rows.append(dict(v=v, win=w, n=len(x), dk=x.sum() / 1e3, eur_d=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)),
                         ex5k=x.sort_values().iloc[:-5].sum() / 1e3))
T = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(f"live days {days.nunique()} {days.min().date()}..{days.max().date()}; base k/day {base.mean() / 1e3:.2f}; loadz coverage {D.loadz.notna().mean():.2f}")
print(T.pivot(index="v", columns="win", values="t").round(2).to_string())
print(T.round(2).to_string(index=False))
pd.DataFrame(R).to_csv(pathlib.Path(__file__).with_name("live_daily.csv"))
