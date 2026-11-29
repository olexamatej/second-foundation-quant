"""SF60 angle C: own/crowd impact at 60 MW and 180 MW sizing grid.

Inputs: research/live_impact/out/hours.csv (rerun research/live_impact/run.py first),
        pnl.jsonl from the VM log copy (default /tmp/sf60/pnl.jsonl).
  .venv/bin/python -I research/sf60_diag/impact/analyze.py [/tmp/sf60/pnl.jsonl]
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
H = pd.read_csv(ROOT / "research/live_impact/out/hours.csv")
PNL = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sf60/pnl.jsonl")

# ---- 1. crowd: do other teams trade our side? (hours.csv, live curves) ----
print("== crowd alignment (hours where we traded) ==")
for ph, g in H[H.own_net.abs() > 0].groupby("phase"):
    s = np.sign(g.own_net)
    same = (np.sign(g.others) == s).mean()
    print(f"phase{ph}: hours {len(g)}  corr(own,others) {np.corrcoef(g.own_net, g.others)[0,1]:+.2f}  "
          f"others same side {same:.0%}  mean others·sgn(own) {np.mean(g.others*s):+.0f} MW  |own| {g.own_net.abs().mean():.0f} MW  "
          f"dP_us·sgn {np.mean(g.dP_us*s):+.3f} EUR")

# ---- 2. per-hour live PnL at 20 vs 60 MW ----
rows = []
for line in open(PNL):
    r = json.loads(line)
    if r.get("voided_by") or not r.get("hours"):
        continue
    ph = 60 if r["n_orders"] > 48 else 20
    by = {}
    for x in r["hours"]:
        sg = 1 if x["side"] == "buy" else -1
        b = by.setdefault(x["hour"], dict(q=0.0, pnl=0.0, da=x["da"], re=x["realised"]))
        b["q"] += sg * x["filled"]; b["pnl"] += x["pnl"]
    for h, b in by.items():
        rows.append(dict(day=r["day"], phase=ph, hour=h, **b))
D = pd.DataFrame(rows)
D = D[D.q.abs() > 1e-9]
D["aq"] = D.q.abs(); D["edge"] = np.sign(D.q) * (D.re - D.da)   # EUR/MWh captured, net of our own impact
print("\n== live edge per MWh (net of own impact) ==")
for ph, g in D.groupby("phase"):
    dd = g.groupby("day").agg(pnl=("pnl", "sum"), mwh=("aq", "sum"))
    e = g.pnl.sum() / g.aq.sum()
    eday = dd.pnl / dd.mwh
    print(f"phase{ph}: days {len(dd)}  EUR/day {dd.pnl.mean():8.0f}  MWh/day {dd.mwh.mean():6.0f}  "
          f"edge {e:5.2f} EUR/MWh (day-mean {eday.mean():.2f} ± {eday.std()/np.sqrt(len(dd)):.2f})  hit {np.mean(g.edge>0):.0%}  mean|q| {g.aq.mean():.1f}")

# ---- 3. 180 MW grid on the live 60 MW hours ----
# gross per-MW edge g = edge + K·|q60| (adds back own total impact); at 180: q = min(180, 3·m·|q60|), PnL = q·(g − K·q)
P60 = D[D.phase == 60]
ndays = P60.day.nunique()
KS = {"0.0087 (DA only, hist)": 0.0087, "0.020": 0.020, "0.028 (bot: DA+real)": 0.028, "0.022 (measured phase60)": 0.0222}
MS = [0.25, 0.5, 0.75, 1.0]
print(f"\n== expected EUR/day at 180 MW, {ndays} live 60 MW days, q180 = min(180, 3·m·|q60|) ==")
print("K \\ m".ljust(26) + "".join(f"{m:>10}" for m in MS) + "   m* (unconstrained)")
for name, K in KS.items():
    g = P60.edge + K * P60.aq
    out = []
    for m in MS:
        q = np.minimum(180, 3 * m * P60.aq)
        out.append((q * (g - K * q)).sum() / ndays)
    # m* maximising sum 3m|q|(g − K·3m|q|)
    mstar = (P60.aq * g).sum() / (2 * K * 3 * (P60.aq ** 2).sum())
    print(name.ljust(26) + "".join(f"{v:10.0f}" for v in out) + f"   {mstar:.2f}")
# CI for the measured K: spread slope -0.0222 ± 0.0027 (phase60, day FE, cluster SE)
for K in (0.0222 - 1.96 * 0.0027, 0.0222 + 1.96 * 0.0027):
    g = P60.edge + K * P60.aq
    print(f"  K={K:.4f}: m* {(P60.aq*g).sum()/(2*K*3*(P60.aq**2).sum()):.2f}")
# day-level dispersion of the m=1 vs m=0.5 difference at measured K
K = 0.0222; g = P60.edge + K * P60.aq
pd_ = lambda m: (np.minimum(180, 3*m*P60.aq) * (g - K*np.minimum(180, 3*m*P60.aq))).groupby(P60.day).sum()
d = pd_(0.5) - pd_(1.0)
print(f"\nm=0.5 minus m=1.0 at K=0.0222: {d.mean():+.0f} ± {d.std()/np.sqrt(len(d)):.0f} EUR/day (paired over days)")

# ---- 4. same-season control + crowd erosion ----
print("\n== same-season control (July 2025, 20 MW) ==")
j = D[(D.phase == 20) & (D.day >= "2025-07-01")]
dd = j.groupby("day").agg(pnl=("pnl", "sum"), mwh=("aq", "sum"))
print(f"July20: days {len(dd)} EUR/day {dd.pnl.mean():.0f} edge {j.pnl.sum()/j.aq.sum():.2f} EUR/MWh hit {np.mean(j.edge>0):.0%}")

H["hour"] = pd.to_datetime(H.t, utc=True).dt.strftime("%H")
M = D.merge(H[["day", "hour", "others", "own_net", "dP_us"]], on=["day", "hour"], how="inner")
M["w"] = M.others * np.sign(M.q)  # other teams' filled flow on our side, MW
print("\n== edge vs crowd on our side (hour level, day-clustered SE) ==")
for ph, g in M.groupby("phase"):
    X = np.c_[np.ones(len(g)), g.w]; y = g.edge.values
    b, *_ = np.linalg.lstsq(X, y, rcond=None); e = y - X @ b
    XtXi = np.linalg.inv(X.T @ X)
    meat = sum(np.outer(X[i].T @ e[i], X[i].T @ e[i]) for i in [np.where(g.day.values == d)[0] for d in g.day.unique()])
    se = np.sqrt(np.diag(XtXi @ meat @ XtXi))
    q = pd.qcut(g.w, 4)
    print(f"phase{ph}: n {len(g)} slope {b[1]:+.4f} ± {se[1]:.4f} EUR/MWh per MW crowd; mean w {g.w.mean():.0f}; "
          f"edge by crowd quartile {[round(v,1) for v in g.groupby(q, observed=True).edge.mean()]}")

# crowd scaling scenario at 180 MW: others' same-side flow grows from W60 to W180 = s·W60, each MW eroding k_c
W60 = M[M.phase == 60].w.mean()
print(f"\n== 180 MW EUR/day with crowd growth (K own = 0.0222, k_crowd = 0.016 = spread slope on others) ==")
for s in (1.0, 2.0, 3.0):
    K = 0.0222; g = P60.edge + K * P60.aq - 0.016 * (s - 1) * W60
    out = [(np.minimum(180, 3*m*P60.aq) * (g - K*np.minimum(180, 3*m*P60.aq))).sum()/ndays for m in MS]
    print(f"crowd ×{s:.0f} (W {s*W60:.0f} MW): " + "  ".join(f"m{m}: {v:7.0f}" for m, v in zip(MS, out)))
