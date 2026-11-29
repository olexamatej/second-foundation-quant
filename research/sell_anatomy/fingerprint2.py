"""Round 2 copy of fingerprint.py on /tmp/sell_anat2 (r3 to 2027-12-09, OOS windows added). Sell-day fingerprint: univariate AUC by period and walk-forward logistic AUC / hit-rate (fit on days <= D-2)."""
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
F = pd.read_parquet("/tmp/sell_anat2/feat.parquet").drop(columns=["fd_load"])
FEATS = ["shm", "jz", "wind_lvl", "fd_wind", "sd_wind", "solar_lvl", "fd_solar", "sd_solar", "load_lvl", "sd_load",
         "fd_net", "nl_lvl", "th", "dth", "dnl", "da1", "da_tr", "da1_rng", "y2", "sh2", "sell2", "sellrate28",
         "wkend", "mon", "sdoy", "cdoy", "y1m"]
PER = ["arch", "r1", "r2", "r3"]
def auc(y, x):
    ok = np.isfinite(x) & np.isfinite(y)
    return roc_auc_score(y[ok], x[ok]) if ok.sum() > 20 and len(set(y[ok])) == 2 else np.nan
rows = []
for f in FEATS:
    r = {"feat": f}
    for p in PER + ["all"]:
        x = F if p == "all" else F[F.per == p]
        r[p] = auc(x.sell.values, x[f].values)
    rows.append(r)
U = pd.DataFrame(rows).set_index("feat")
U["consistent"] = (np.sign(U[PER] - 0.5).nunique(axis=1) == 1)
print("== univariate AUC for sell-day (>0.5 = higher value -> more sell), arch 2023-24 / r1 / r2 / r3")
print(U.round(3).to_string())
# r3 split: before and inside the re-clear window
r3 = F[F.per == "r3"]
print("\nr3 sell days AUC, pre 04-05 vs 04-05..:")
for f in FEATS:
    a, b = r3[r3.index < "2027-04-05"], r3[r3.index >= "2027-04-05"]
    print(f"  {f:11s} {auc(a.sell.values, a[f].values):.3f} {auc(b.sell.values, b[f].values):.3f}")

# walk-forward logistic: refit at each month start on days < month start - 1 day (labels known through D-2)
def wf(cols, start="2024-01-01", C=0.3):
    X = F[cols].copy(); X = X.fillna(X.mean())
    out = pd.Series(np.nan, index=F.index)
    months = sorted(set(F.index[F.index >= start].str[:7]))
    for mo in months:
        cut = (pd.Timestamp(mo + "-01") - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        tr = F.index < cut; te = F.index.str[:7] == mo
        mu, sd = X[tr].mean(), X[tr].std() + 1e-9
        lr = LogisticRegression(C=C, max_iter=2000).fit(((X[tr] - mu) / sd).values, F.sell[tr].values)
        out[te] = lr.predict_proba(((X[te] - mu) / sd).values)[:, 1]
    return out
SETS = {"gate_all_noshm": [f for f in FEATS if f not in ("shm", "y1m")],
        "gate_all": [f for f in FEATS if f != "y1m"],
        "gate_all+lag1": FEATS,
        "shm_only": ["shm"],
        "fund": ["fd_wind", "fd_solar", "fd_net", "jz", "wind_lvl", "solar_lvl", "nl_lvl", "dnl", "dth", "th"],
        "price_regime": ["da1", "da_tr", "da1_rng", "y2", "sh2", "sell2", "sellrate28"],
        "disagree": ["sd_wind", "sd_solar", "sd_load"],
        "calendar": ["wkend", "mon", "sdoy", "cdoy"]}
P = {}
print("\n== walk-forward logistic (monthly refit, train < month start - 1d), OOS AUC by period; base rate in brackets")
for nm, cols in SETS.items():
    p = wf(cols); P[nm] = p
    line = f"  {nm:15s}"
    for per in ["arch", "r1", "r2", "r3"]:
        x = F[(F.per == per) & p.notna()]
        line += f" {per} {auc(x.sell.values, p[x.index].values):.3f}"
    x = F[p.notna() & (F.index >= "2027-04-05")]
    line += f" | r3 04-05.. {auc(x.sell.values, p[x.index].values):.3f}"
    x = F[p.notna() & (F.index >= "2027-07-01")]
    line += f" | OOS 07-01..12-09 {auc(x.sell.values, p[x.index].values):.3f}"; x = F[p.notna() & (F.index >= "2027-09-23")]; line += f" | 09-23.. {auc(x.sell.values, p[x.index].values):.3f}"
    print(line)
# hit-rate of the top tercile flag
p = P["gate_all_noshm"]
for per in ["arch", "r1", "r2", "r3"]:
    x = F[(F.per == per) & p.notna()]; q = p[x.index]
    thr = q.quantile(2 / 3)
    print(f"  top-tercile flag {per}: P(sell|flag) {x.sell[q >= thr].mean():.3f} vs base {x.sell.mean():.3f}, "
          f"P(buy|flag) {x.buy[q >= thr].mean():.3f}")
pd.DataFrame(P).to_parquet("/tmp/sell_anat2/wfprob.parquet")

# PRE-REGISTERED fingerprint (selected on hist only): features whose univariate AUC is on the same side of 0.5 with
# |AUC-0.5| >= 0.005 in each of arch, r1, r2. r3 is not used for selection.
H = U[["arch", "r1", "r2"]]
cons = [f for f in FEATS if f not in ("shm", "y1m") and
        ((H.loc[f] - 0.5).abs().min() >= 0.005) and (np.sign(H.loc[f] - 0.5).nunique() == 1)]
print("\n== hist-consistent set:", cons)
p = wf(cons); P["cons"] = p
for per in ["arch", "r1", "r2", "r3"]:
    x = F[(F.per == per) & p.notna()]
    q = p[x.index]; thr = q.quantile(2 / 3)
    print(f"  cons {per}: AUC {auc(x.sell.values, q.values):.3f}  P(sell|top3) {x.sell[q >= thr].mean():.3f} "
          f"base {x.sell.mean():.3f}  P(buy|top3) {x.buy[q >= thr].mean():.3f} base {x.buy.mean():.3f}")
for a_, b_ in (("2027-04-05", "9999"), ("2027-05-01", "2027-07-01"), ("2027-07-01", "2027-09-23"), ("2027-09-23", "9999"), ("2027-07-01", "9999")):
    x = F[p.notna() & (F.index >= a_) & (F.index < b_)]
    print(f"  cons {a_}..{b_}: AUC {auc(x.sell.values, p[x.index].values):.3f} n {len(x)} sells {int(x.sell.sum())}")
pd.DataFrame(P).to_parquet("/tmp/sell_anat2/wfprob.parquet")

# Round 2, new angle: the loss event is "gate book long AND day ends sell". Is the cons score informative *given* we are
# long? Gate intent long = day mean of q_live (0.641*S + 2*shape14 + 80*z*w day, 40*z night) > 0 (needs S: to 09-22).
m = pd.read_parquet("/tmp/sell_anat2/hours.parquet")
S_ = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
m["ql"] = np.clip(np.where(m.h < 6, 40 * m.z.fillna(0), 0.641 * S_ + 2 * m.sh + 80 * m.z.fillna(0) * m.jw), -180, 180)
qb = m.groupby("day").ql.mean(); hasS = m.groupby("day").S.apply(lambda s: s.notna().mean() > 0.5)
F["qlbar"] = qb.reindex(F.index); F["hasS"] = hasS.reindex(F.index).fillna(False)
print("\n== conditional on gate book long (qlbar>0): P(sell), AUC of cons p for sell, and of shm")
for nm, a_, b_ in (("arch(S 07-23..)", "2023-07-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"), ("r2", "2025-07-31", "2026-11-23"),
                   ("r3 ..09-22", "2026-11-23", "2027-09-23"), ("OOS 07-01..09-22", "2027-07-01", "2027-09-23")):
    x = F[(F.index >= a_) & (F.index < b_) & F.hasS & P["cons"].notna()]
    L = x[x.qlbar > 0]; Sh = x[x.qlbar < 0]
    print(f"  {nm:17s} long days {len(L):3d} P(sell|long) {L.sell.mean():.3f} (short days P(buy|short) {Sh.buy.mean():.3f})"
          f" | AUC cons|long {auc(L.sell.values, P['cons'][L.index].values):.3f}  AUC -qlbar|long {auc(L.sell.values, -L.qlbar.values):.3f}")
