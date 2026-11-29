"""Robustness of the one survivor: fading the forecaster-deviation nowcast (dev). Reuses mimic.F / mimic.score.
  .venv/bin/python -I research/opp180_els/dev.py > research/opp180_els/out_dev.txt
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mimic as M  # noqa: E402
F = M.F
print("== corr(dev, y), corr(dev, base book), mean dev*y by period/cap")
for (per, c), g in F.assign(per=np.where(F.day >= M.R3, "r3", "pre")).groupby(["per", "cap"]):
    print(per, c, len(g) // 24, "days  corr(dev,y)", round(g.dev.corr(g.y), 3), " corr(dev,base)", round(g.dev.corr(g.qu), 3),
          " corr(dev,qlog)", round(g.dev.corr(g.qlog), 3))
print("\n== by r3 month corr(dev,y)")
r = F[F.day >= M.R3]; print(r.groupby(r.day.str[:7]).apply(lambda g: round(g.dev.corr(g.y), 3)).to_dict())
print("\n== variants (K 0.0195 then 0.03)")
day = F.h >= 6
for K in (0.0195, 0.03):
    for n, dl in {"dev fade -5 MW/10EUR": -0.5 * F.dev.fillna(0),
                  "dev fade -10 MW/10EUR": -1.0 * F.dev.fillna(0),
                  "dev fade -10, day 06-23 only": np.where(day, -1.0 * F.dev.fillna(0), 0.0),
                  "dev fade -10, night 00-05 only": np.where(~day, -1.0 * F.dev.fillna(0), 0.0),
                  "dev fade sign*10 MW (|dev|>5)": np.where(F.dev.abs() > 5, -10.0 * np.sign(F.dev.fillna(0)), 0.0)}.items():
        M.score(np.asarray(dl, float), K, n)
    print()
print("== pre-r3 halves for dev fade -10 (K 0.0195)")
d = F.assign(dl=np.clip(F.qu - F.dev.fillna(0), -180, 180) - F.qu)
d["pnl"] = d.dl * (d.y + 0.0195 * d.qlog) - 0.0195 * ((d.qu + d.dl) ** 2 - d.qu ** 2)
s = d.groupby("day").pnl.sum()
for lo, hi in [("2025-07-31", "2025-11-30"), ("2025-12-01", "2026-04-30"), ("2026-05-01", "2026-11-22"), ("2026-11-23", "2027-02-28"),
               ("2027-03-01", "2027-04-30"), ("2027-05-01", "2027-06-30")]:
    x = s[(s.index >= lo) & (s.index <= hi)]
    print(lo, hi, len(x), round(x.mean()), round(M.tstat(x), 2))

print("\n== EQF's other visible lever: a flat short tilt since March (const -48..-71 MW in Mar-Jun fits)")
for K in (0.0195, 0.03):
    for n, dl in {"flat short -20 MW all hours": np.full(len(F), -20.0),
                  "flat short -20 MW 06-23": np.where(day, -20.0, 0.0)}.items():
        M.score(dl, K, n)
