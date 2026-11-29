"""Tier A/B per variant: history (hist.parquet, 550 d) vs live re-clear (cf_days + cf_days_oos) -> out_tiers.txt.
t_live = 2026 live 03-05..06-21 (books verified against the bot; July excluded, a second writer replaced our books)
and, separately, the 2025 counterfactual at 60 MW (03-05..09-30). z = (t_hist + t_live)/sqrt(2)."""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; O = ROOT / "data/sf_mayjun"
H = pd.read_parquet(O / "hist.parquet")
D = pd.concat([pd.read_parquet(O / "cf_days.parquet"), pd.read_parquet(O / "cf_days_oos.parquet")]).drop_duplicates(["day", "cap"])
K = "0.0195"
def st(x):
    x = np.asarray(x, float); return x.mean(), x.mean() / x.std(ddof=1) * np.sqrt(len(x)), np.sort(x)[:-5].mean()
L26 = D[(D.cap == "60") & D.day.between("2026-03-05", "2026-06-21")]
JUL = D[(D.cap == "60") & D.day.between("2026-06-22", "2026-07-16")]
S25 = D[(D.cap == "60") & D.day.between("2025-03-05", "2025-09-30")]
print(f"{'variant':7s} {'hist mean (t) [ex5]':>24s} {'live26 to 06-21 (t) [ex5]':>27s} {'JUL hold-out':>14s} {'S25@60 (t)':>14s} {'z26':>5s} {'z25':>5s}")
for v in ("solar", "night", "h13off", "wind", "k1c30", "s25cfg", "f20"):
    h = st(H[v] - H.live) if v in H else (np.nan,) * 3
    l = st(L26[f"{v}@{K}"] - L26[f"live@{K}"]); j = st(JUL[f"{v}@{K}"] - JUL[f"live@{K}"]); s = st(S25[f"{v}@{K}"] - S25[f"live@{K}"])
    print(f"{v:7s} {h[0]:+7.0f} ({h[1]:+5.2f}) [{h[2]:+6.0f}] {l[0]:+8.0f} ({l[1]:+5.2f}) [{l[2]:+6.0f}] {j[0]:+6.0f} ({j[1]:+4.1f}) "
          f"{s[0]:+6.0f} ({s[1]:+4.1f}) {(h[1]+l[1])/2**.5:+5.2f} {(h[1]+s[1])/2**.5:+5.2f}")
