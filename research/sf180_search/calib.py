"""Does the crowd ×w projection work? Back-test it on the 20 → 60 MW transition.

Project 20 MW days (2025-03..07-30) to a 60 MW world with ×w and compare with what the 60 MW days actually
show: the slope of the realised spread S on Ŝ and the PnL per MW of the book.
Run: .venv/bin/python -I research/sf180_search/calib.py > research/sf180_search/out_calib.txt
"""
import numpy as np
import pandas as pd

from search import K_SIZE, KC, ROOT, hrs

tab = pd.read_pickle(ROOT / "research" / "live_impact" / "out" / "crowd_table.pkl").dropna(subset=["S", "s_hat"])
p20 = tab[(tab.d >= "2025-03-01") & (tab.d < "2025-07-31")]
p60 = tab[tab.d >= "2025-07-31"]
K = 0.0195


def slope(y, x):
    return float(np.polyfit(x, y, 1)[0])


def per_day(g, cap, s):
    q = np.clip(g.s_hat / (2 * K_SIZE), -cap, cap)
    q = q.where(~hrs(g.hr, 0, 5), 0)
    return float((q * (s - K * q)).groupby(g.d).sum().mean())


for name, g in (("20 MW (03-01..07-30)", p20), ("60 MW (07-31..12-21)", p60)):
    sn = g.S + K * g.own
    print(f"{name}: {g.d.nunique()} d, slope S_no_own~Ŝ {slope(sn, g.s_hat):.3f}, others~Ŝ {slope(g.others, g.s_hat):.1f} MW per EUR, "
          f"others·sign(Ŝ) {float((g.others*np.sign(g.s_hat)).mean()):.0f} MW/h")
a20, a60 = slope(p20.others, p20.s_hat), slope(p60.others, p60.s_hat)
w = a60 / a20
sn20 = p20.S + K * p20.own
print(f"\nobserved crowd multiplier 20→60 (others per EUR of Ŝ): ×{w:.2f}")
for ww in (1, 2, w, 3):
    s_w = sn20 - KC * (ww - 1) * p20.others
    print(f"20 MW days projected to 60 MW, crowd ×{ww:.2f}: slope {slope(s_w, p20.s_hat):.3f}, "
          f"book (cap 60, 00-05 off) {per_day(p20, 60, s_w):,.0f} EUR/day")
print(f"actual 60 MW days, same book: {per_day(p60, 60, p60.S + K * p60.own):,.0f} EUR/day, "
      f"slope {slope(p60.S + K * p60.own, p60.s_hat):.3f}")
# implied 180 MW slope per crowd world from 60 MW days
sn60 = p60.S + K * p60.own
for ww in (1, 2, 3):
    print(f"60 MW days projected to 180 MW crowd ×{ww}: slope S~Ŝ {slope(sn60 - KC*(ww-1)*p60.others, p60.s_hat):.3f}")
