"""Variant table from data/sf_mayjun/cf_days.parquet (+ history from data/sf_mayjun/hist_*.csv when present).

  .venv/bin/python research/sf_mayjun/table.py > research/sf_mayjun/out_table.txt
"""
import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
D = pd.read_parquet(ROOT / "data/sf_mayjun/cf_days.parquet")
_O = ROOT / "data/sf_mayjun/cf_days_oos.parquet"  # cf_oos.py: 2026-06-22.. and 2025-07-31..09-30, same code path
if _O.exists():
    D = pd.concat([D, pd.read_parquet(_O)], ignore_index=True).drop_duplicates(["day", "cap"], keep="first")
V = ["solar", "night", "h13off", "wind", "k1c30", "s25cfg", "f20"]
K = "0.0195"


def st(x):
    x = np.asarray(x, float)
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
    ex = np.sort(x)[:-5].mean() if len(x) > 10 else np.nan  # drop the 5 best days
    return x.mean(), t, ex


L = D[(D.cap == "60") & (D.day >= "2026")]
L0 = L[L.day <= "2026-06-21"]
print("=== parity 2026 to 06-21 (rebuilt live book vs bot tranches; rebuilt re-clear vs actual PnL)")
for lab, X in (("03-05..06-21", L0), ("06-22.. hold-out", L[L.day > "2026-06-21"])):
    print(f"{lab}: days {len(X)}  book parity mean {X.parity.mean():.4f}  "
          f"days |reclear−actual|<1€: {(np.abs(X[f'live@{K}'] - X.actual) < 1).sum()}  "
          f"pred-vs-feats Ŝ max {X.pred_diff.max():.2e}")
W = {"CTRL26 03-05..05-03": (L, "2026-03-05", "2026-05-03"), "MJ26 05-04..06-21": (L, "2026-05-04", "2026-06-21"),
     "MJ26b 05-10..06-21": (L, "2026-05-10", "2026-06-21"), "JUL26 06-22..07-16 hold-out": (L, "2026-06-22", "2026-07-16"),
     "LIVE26 03-05..07-16": (L, "2026-03-05", "2026-07-16")}
for cap in ("20", "60"):
    S = D[(D.cap == cap) & (D.day < "2026")]
    W[f"MJ25 05-04..06-30 @{cap}"] = (S, "2025-05-04", "2025-06-30")
    W[f"CT25 03-05..05-03 @{cap}"] = (S, "2025-03-05", "2025-05-03")
    W[f"S25 all 03-05..09-30 @{cap}"] = (S, "2025-03-05", "2025-09-30")
print(f"\n=== Δ(variant − live) EUR/day, re-clear K {K}; cells: mean (t) [mean without 5 best Δ days]")
print(f"{'window':28s} {'n':>3s} {'live/d':>7s} " + " ".join(f"{v:>21s}" for v in V))
for lab, (X, a, b) in W.items():
    x = X[(X.day >= a) & (X.day <= b)]
    cells = []
    for v in V:
        m, t, ex = st(x[f"{v}@{K}"] - x[f"live@{K}"])
        cells.append(f"{m:7.0f} ({t:+.1f}) [{ex:6.0f}]")
    print(f"{lab:28s} {len(x):3d} {x[f'live@{K}'].mean():7.0f} " + " ".join(cells))
print("\n=== K sensitivity, MJ26 and CTRL26 Δ mean (t) at K .0087 / .028")
for lab in ("CTRL26 03-05..05-03", "MJ26 05-04..06-21"):
    X, a, b = W[lab]; x = X[(X.day >= a) & (X.day <= b)]
    print(lab, " ".join(f"{v}: " + " / ".join(f"{st(x[f'{v}@{k}'] - x[f'live@{k}'])[0]:.0f} ({st(x[f'{v}@{k}'] - x[f'live@{k}'])[1]:+.1f})" for k in ("0.0087", "0.028")) for v in V))

print("\n=== where solar/night Δ sits by hour block (MJ26, CTRL26, MJ25@20), EUR/day")
blk = {"00-05": range(0, 6), "06-08": range(6, 9), "09-15": range(9, 16), "16-19": range(16, 20), "20-23": range(20, 24)}
for lab in ("CTRL26 03-05..05-03", "MJ26 05-04..06-21", "JUL26 06-22..07-16 hold-out", "MJ25 05-04..06-30 @20", "MJ25 05-04..06-30 @60"):
    X, a, b = W[lab]; x = X[(X.day >= a) & (X.day <= b)]
    for v in ("solar", "night", "k1c30", "f20"):
        d = np.stack(x[f"{v}@h"].to_numpy()) - np.stack(x["live@h"].to_numpy())
        print(f"  {lab:24s} {v:6s} " + " | ".join(f"{k} {d[:, list(r)].sum(1).mean():6.0f} (t {st(d[:, list(r)].sum(1))[1]:+.1f})" for k, r in blk.items()))

print("\n=== solar adjustment vs realised residual (spread − Ŝ_live), hours 06-18")
import json, sys
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_refit2")]
import livedata as ld
sp = ld.live_spreads().set_index("delivery_utc").spread
for lab in ("CTRL26 03-05..05-03", "MJ26 05-04..06-21", "JUL26 06-22..07-16 hold-out", "MJ25 05-04..06-30 @20", "CT25 03-05..05-03 @20"):
    X, a, b = W[lab]; x = X[(X.day >= a) & (X.day <= b)]
    r = []
    for _, row in x.iterrows():
        d0 = pd.Timestamp(row.day, tz="UTC")
        for h in range(6, 19):
            t = d0 + pd.Timedelta(hours=h)
            if t in sp.index:
                r.append((row.solar[h], sp[t] - row.S[h], row.S[h], sp[t]))
    r = np.array(r)
    flip = np.sign(r[:, 2] + r[:, 0]) != np.sign(r[:, 2])
    print(f"  {lab:24s} n {len(r)} corr(adj, resid) {np.corrcoef(r[:, 0], r[:, 1])[0, 1]:+.3f}  mean adj {r[:, 0].mean():+.1f}  "
          f"mean resid {r[:, 1].mean():+.1f}  flips {flip.sum()} hit(flip side) {(np.sign(r[flip, 2] + r[flip, 0]) == np.sign(r[flip, 3])).mean():.2f}")
