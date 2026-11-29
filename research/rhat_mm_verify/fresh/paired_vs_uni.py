"""Paired Δ/day vs the live UNI 0.55 (1dc4ceb): what would replace live. Reads duel.py rows."""
import numpy as np, pandas as pd
R = pd.read_parquet("/tmp/sf_dh_fresh/duel_rows.parquet")
days = sorted(R.day.unique()); MID = days[len(days) // 2]
def daily(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]; return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()
def st(x):
    n = len(x); t = x.mean() / x.std(ddof=1) * np.sqrt(n); ex5 = x.sort_values().iloc[:-5].mean()
    return f"{x.mean()/1e3:+5.1f}k t{t:+5.2f} ex5{ex5/1e3:+5.1f}k"
W = [("R3 all", days[0], days[-1]), ("old<=04-04", days[0], "2027-04-04"), ("04-05..07-03", "2027-04-05", "2027-07-03"),
     ("07-04..07-30", "2027-07-04", days[-1]), ("H1", days[0], days[len(days) // 2 - 1]), ("H2", MID, days[-1])]
for k in (0.0087, 0.02, 0.028):
    u = daily("UNI", k); print(f"== k={k} Δ vs UNI0.55")
    for n in ("BL", "BOOK120", "BOOK"):
        d = daily(n, k) - u
        print(f"  {n:7s} " + " | ".join(f"{w}: {st(d[(d.index >= a) & (d.index <= b)])}" for w, a, b in W))
for n in ("UNI", "BL", "BOOK120", "BOOK"):
    x = daily(n, 0.02); c = x.cumsum(); print(n, "mean", round(x.mean()), "worst day", round(x.min()), "maxDD", round((c - c.cummax()).min()))
