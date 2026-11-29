"""Exploratory D: dda overlay Ŝ' = Ŝ + β·dda (β from history only), proxy book, paired daily Δ.
.venv/bin/python -I research/dayside_trendday/econ.py > research/dayside_trendday/out_econ.txt"""
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
K, CAP = 0.0195, 60.0
H = pd.read_parquet(ROOT / "data/dayside_trendday/hourly.parquet"); H["day"] = H.index.floor("D")
D = pd.read_parquet(ROOT / "data/dayside_trendday/daily.parquet")
hist = D[(D.src == "hist") & (D.index >= "2023-07-01") & (D.nshat == 24)].dropna(subset=["dda"])
live = D[(D.src == "live") & (D.index >= "2025-01-10") & (D.index <= "2026-07-16") & (D.nshat == 24)].dropna(subset=["dda"])
beta = np.polyfit(hist.dda, hist.r, 1)[0]
print(f"beta (hist OLS r on dda) = {beta:.4f} €/MWh per €/MWh; sd(dda) hist {hist.dda.std():.1f} live {live.dda.std():.1f}")


def pnl(h, s):
    q = np.clip(s / (2 * K), -CAP, CAP) * (h.index.hour >= 6)
    return (q * (h.spread - K * q)).groupby(h.day).sum()


def stats(d):
    n = len(d); t = d.mean() / (d.std(ddof=1) / np.sqrt(n)); ex5 = d.sort_values().iloc[:-5].mean()
    mo = d.groupby(d.index.strftime("%Y-%m")).sum(); h1, h2 = d.iloc[: n // 2], d.iloc[n // 2:]
    th = lambda x: x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    return dict(n=n, d_per_day=round(d.mean(), 1), t=round(t, 2), ex5_per_day=round(ex5, 1), months=f"{(mo>0).sum()}/{(mo<0).sum()}",
                t_h1=round(th(h1), 2), t_h2=round(th(h2), 2))


res = {}
for name, dd in (("hist", hist), ("live", live), ("live60", live[live.index >= "2025-07-31"])):
    h = H[H.day.isin(dd.index)]
    adj = beta * dd.dda.reindex(h.day).to_numpy()
    base, alt = pnl(h, h.shat), pnl(h, h.shat + adj)
    res[name] = stats(alt - base); print(name, "base €/day", round(base.mean()), res[name])
z = (res["hist"]["t"] + res["live"]["t"]) / np.sqrt(2)
print(f"z = {z:.2f}; Tier B pass = {np.sign(res['hist']['t'])==np.sign(res['live']['t']) and z>=2 and min(res['hist']['t_h1'],res['hist']['t_h2'],res['live']['t_h1'],res['live']['t_h2'])>=-1}")
