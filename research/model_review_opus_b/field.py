"""Our cumulative PnL vs the top-5 teams between leaderboard snapshots (runs/live/leaderboard.jsonl). Read-only."""
import json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
rows = []
for f in [ROOT / "runs/live/leaderboard.jsonl", Path("/tmp/sf_r3x/fresh/lb_vm.jsonl")]:
    if f.exists():
        for l in open(f):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if not r.get("as_of"):
                continue
            d = {"as_of": r["as_of"][:10], "us": r["pnl_eur"], "rank": r.get("rank")}
            for _, name, p in r.get("top5") or []:
                d[name] = p
            rows.append(d)
L = pd.DataFrame(rows).sort_values("as_of").drop_duplicates("as_of", keep="last").set_index("as_of")
marks = ["2026-11-23", "2027-04-01", "2027-07-01", "2027-09-11", "2027-11-01", "2027-12-01", L.index.max()]
idx = sorted({L.index[L.index >= m][0] for m in marks if (L.index >= m).any()})
S = L.loc[idx]
print(S[["us", "rank"]].to_string())
cols = [c for c in L.columns if c not in ("us", "rank")]
for a, b in zip(idx[:-1], idx[1:]):
    n = (pd.Timestamp(b) - pd.Timestamp(a)).days
    out = {"us": (L.at[b, "us"] - L.at[a, "us"]) / n}
    for c in cols:
        if pd.notna(L.at[a, c]) and pd.notna(L.at[b, c]):
            out[c] = (L.at[b, c] - L.at[a, c]) / n
    print(f"{a}..{b} ({n} d) EUR/day:", {k: round(v) for k, v in out.items()})
