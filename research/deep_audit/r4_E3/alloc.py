"""C3 rule (frozen): per UTC hour 06-23 pick cap in {0,30,45,60,90,120} maximising TUNE-window re-cleared €/day
(measure_hour.csv pnl columns, Q-HB14) subject to Σ caps ≤ 1080 (= 18 × 60). Exact DP over the grid. TUNE data only."""
import pandas as pd
T = pd.read_csv("/tmp/r4_E3/measure_hour.csv").set_index("g")
G = [0, 30, 45, 60, 90, 120]
val = {h: {0: 0.0, **{c: T.loc[h, f"pnl{c}"] for c in G[1:]}} for h in range(6, 24)}
best = {0: (0.0, [])}
for h in range(6, 24):
    nb = {}
    for b, (v, sch) in best.items():
        for c in G:
            if b + c <= 1080 and (b + c not in nb or nb[b + c][0] < v + val[h][c]):
                nb[b + c] = (v + val[h][c], sch + [c])
    best = nb
v, sch = max(best.values())
print("C3 schedule 06..23:", dict(zip(range(6, 24), sch)), "sum", sum(sch), f"TUNE €/d {v:.0f}")
