import pandas as pd
s = pd.read_csv("out/summary_table.csv")
L = ["| piece | prod metric | clean-room metric | Δ (%) | paired t | months CR better/worse | winner |", "|---|---|---|---|---|---|---|"]
for _, r in s.iterrows():
    w = r.winner
    if r.piece.startswith("[internal]"): w = "n/a (prod struct-only vs prod final; 'clean room' col = s_struct)"
    L.append(f"| {r.piece} | {r.prod_metric} | {r.cr_metric} | {r.delta_pct:+.1f} | {r.t:+.2f} | {r.months_cr_better_worse} | {w} |")
open("out/summary_table.md", "w").write("\n".join(L) + "\n")
print("\n".join(L))
