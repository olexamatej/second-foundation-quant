"""Live 2025 shape check without curves (all v2rs days with a logged Ŝ): flat 1 MW per hour, no impact.
Spread = realised − DA from runs/live/pnl.jsonl (contains our own impact, so this is a sign/shape check only).
  own    sign(Ŝ_h)            day   sign(ΣŜ)          dbT  own if |Ŝ|≥T else day
  topk   own sign in top-k |Ŝ| hours (×24/k so the MWh budget matches)
  .venv/bin/python -I research/sf60_a5/live_sign.py /tmp/a5/pnl.jsonl /tmp/a5/v2rb_shat.jsonl
"""
import json
import sys

import numpy as np
import pandas as pd

best = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
        best[r["day"]] = r
sp = {}
for d, r in best.items():
    for h in r["hours"]:
        if h.get("da") is not None and h.get("realised") is not None:
            sp[pd.Timestamp(f"{d} {int(h['hour']):02d}:00", tz="UTC")] = h["realised"] - h["da"]
S = {pd.Timestamp(j["delivery_utc"]): j["s_hat"] for j in map(json.loads, open(sys.argv[2]))}
df = pd.DataFrame({"s": pd.Series(S), "sp": pd.Series(sp)}).dropna()
df["day"] = df.index.strftime("%Y-%m-%d")
rows = []
for d, g in df.groupby("day"):
    if len(g) < 20:
        continue
    s, x = g.s.values, g.sp.values
    ds = np.sign(s.sum())
    o = {"day": d, "own": (np.sign(s) * x).sum(), "day_": (ds * x).sum()}
    for T in (6, 13):
        o[f"db{T}"] = (np.where(np.abs(s) >= T, np.sign(s), ds) * x).sum()
    for k in (4, 8, 12):
        i = np.argsort(-np.abs(s))[:k]
        o[f"top{k}"] = (np.sign(s[i]) * x[i]).sum() * 24 / k
    rows.append(o)
R = pd.DataFrame(rows).set_index("day")


def st(x):
    return f"{x.sum():8.0f} t {x.mean()/x.std()*np.sqrt(len(x)):5.2f} ex5 {x.sort_values().iloc[:-5].sum():8.0f}"


print(f"days {len(R)} {R.index.min()}..{R.index.max()}  (€ per 1 MW flat, Δ vs own)")
for per, sub in [("all", R), ("Jan-Jun", R[R.index < "2025-07"]), ("Jul-Oct", R[R.index >= "2025-07"])]:
    print(f"-- {per} n={len(sub)}  own {sub.own.sum():.0f}")
    for c in R.columns[1:]:
        print(f"   {c:6s} Δ {st(sub[c] - sub.own)}")
R.to_csv(__import__("pathlib").Path(__file__).parent / "out" / "live_sign_daily.csv")
