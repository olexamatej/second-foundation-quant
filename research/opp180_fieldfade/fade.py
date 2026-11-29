"""Field-direction fade from observed team behaviour (krejzac), gate-legal (inputs <= D-2).

Estimators of the field's net for day D (sum over the 20 other teams, MW; normalised by the era cap):
  IMP2   : sum of others' implied_avg_mw on D-2 (krejzac: pnl/sum(spread), 0 when |.|>cap)
  IMPE   : EWMA (halflife 3d) of the same over days <= D-2
  BETA   : per team, OLS over the trailing 42 days <= D-2 of pnl_i,d = a_i + b_i * sum_h y_d,h;
           field = sum_i b_i  (average flat-equivalent exposure, skill goes to a_i)
  BLOCK  : per team, ridge over trailing 42 days of pnl_i,d = a_i + sum_b b_ib * Y_b,d  (blocks 00-05,06-11,12-17,18-23);
           field_b = sum_i b_ib, hour-specific
  BETAX  : BETA residualised (walk-forward, 120d) on the trailing 7d mean spread (pure position, not lagged-spread momentum)
Pre-registered increment: q_h = -k * clip(z, -2, 2) * cap/180, k = 20 MW, hours 06-23, z = (field_hat - mean60)/sd60
(trailing 60 days of field_hat, <= D-2). Combined book clipped to the era cap.
dPnL_h = q*y - K*q*(n+q) with n our logged net. K 0.0195 (and 0.03 via argv).
hist = r1+r2 (2025-01-01..2026-11-22, caps 20/60), live = r3 (cap 180).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data/opp180_fieldfade"
K = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0195
KM, W, ZW = 20.0, 42, 60
BLOCKS = [(0, 6), (6, 12), (12, 18), (18, 24)]

T = pd.read_parquet(D / "teams.parquet"); H = pd.read_parquet(D / "hours.parquet")
days = sorted(H.day.unique()); di = {d: i for i, d in enumerate(days)}
cap = H.groupby("day").cap.first().reindex(days).values
era = np.array(["r3" if c == 180 else ("r1" if d < "2025-08-01" else "r2") for d, c in zip(days, cap)])
Yh = H.pivot(index="day", columns="h", values="y").reindex(days).values           # (nd,24)
Nh = H.pivot(index="day", columns="h", values="n").reindex(days).fillna(0).values   # null = flat (pnl 0)
o = T[~T.is_us]
P = o.pivot(index="day", columns="team", values="pnl").reindex(days).fillna(0).values   # (nd, 20)
I = o.pivot(index="day", columns="team", values="imp").reindex(days).fillna(0).values
nd = len(days)
Sy = Yh.sum(1); Yb = np.stack([Yh[:, a:b].sum(1) for a, b in BLOCKS], 1)

# --- estimators, value for day D uses rows <= D-2 ---
imp = I.sum(1) / cap
f = {}
f["IMP2"] = np.r_[np.nan, np.nan, imp[:-2]]
e = pd.Series(imp).ewm(halflife=3).mean().values
f["IMPE"] = np.r_[np.nan, np.nan, e[:-2]]
beta = np.full(nd, np.nan); blk = np.full((nd, 4), np.nan)
for d in range(W + 2, nd):
    s = slice(d - 1 - W, d - 1)                     # days d-1-W .. d-2
    X = np.c_[np.ones(W), Sy[s]]
    b = np.linalg.lstsq(X, P[s], rcond=None)[0]     # (2, teams)
    beta[d] = b[1].sum() / cap[d - 2]               # caps change between eras: normalise by cap of window end
    Xb = np.c_[np.ones(W), Yb[s]]; sc = Xb.std(0); sc[0] = 1; Xs = Xb / sc
    lam = np.eye(5) * 0.1 * W; lam[0, 0] = 0
    bb = np.linalg.solve(Xs.T @ Xs + lam, Xs.T @ P[s]) / sc[:, None]
    blk[d] = bb[1:].sum(1) / cap[d - 2]
f["BETA"] = beta
ybar7 = pd.Series(Yh.mean(1)).rolling(7).mean().values; ybar7 = np.r_[np.nan, np.nan, ybar7[:-2]]
bx = np.full(nd, np.nan)
for d in range(150, nd):
    s = np.arange(d - 120, d - 1); m = ~np.isnan(beta[s]) & ~np.isnan(ybar7[s])
    if m.sum() < 60: continue
    c = np.polyfit(ybar7[s][m], beta[s][m], 1)
    bx[d] = beta[d] - np.polyval(c, ybar7[d])
f["BETAX"] = bx

def zs(x):
    s = pd.Series(x); mu = s.rolling(ZW, min_periods=40).mean().shift(1); sd = s.rolling(ZW, min_periods=40).std().shift(1)
    return ((s - mu) / sd).values   # x[d] already uses <=D-2, so its own trailing window is legal
Z = {k: zs(v) for k, v in f.items()}
ZB = np.stack([zs(blk[:, j]) for j in range(4)], 1)

def tstat(x):
    x = x[~np.isnan(x)]; return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan

out = []
def pr(*a):
    s = " ".join(str(x) for x in a); print(s); out.append(s)

# validation vs decoded crowd (r1/r2)
L = pd.read_parquet(ROOT / "data/e180_fade/live.parquet")
cr = L.groupby("day").crowd.mean().reindex(days).values / cap      # mean hourly decoded field MW / cap
pr(f"== K={K}  data {days[0]}..{days[-1]}  ({nd} days; r3 {np.sum(era=='r3')})")
pr("1) Persistence and validation (corr, day level)")
pr("   decoded crowd (r1/r2): corr(imp_D, crowd_D) %.2f  ac2(crowd) %.2f" % (
    pd.Series(imp).corr(pd.Series(cr)), pd.Series(cr).autocorr(2)))
for k, v in f.items():
    pr("   %-6s corr w/ decoded crowd_D %.2f | corr w/ imp_D (all) %.2f, r3 %.2f" % (
        k, pd.Series(v).corr(pd.Series(cr)), pd.Series(v).corr(pd.Series(imp)),
        pd.Series(v[era == 'r3']).corr(pd.Series(imp[era == 'r3']))))

pr("2) Does predicted field direction move the spread against them? corr(z_D, mean y_D 06-23), and quintile mean y (EUR/MWh)")
yd = Yh[:, 6:].mean(1)
for k, z in Z.items():
    row = []
    for e_ in ["r1", "r2", "r3"]:
        m = (era == e_) & ~np.isnan(z)
        c = np.corrcoef(z[m], yd[m])[0, 1]; q = pd.qcut(z[m], 5, labels=False)
        row.append("%s c%+.2f Q1 %+.1f Q5 %+.1f" % (e_, c, yd[m][q == 0].mean(), yd[m][q == 4].mean()))
    pr("   %-6s " % k + " | ".join(row))
for j, (a, b) in enumerate(BLOCKS):
    row = []
    for e_ in ["r1", "r2", "r3"]:
        m = (era == e_) & ~np.isnan(ZB[:, j]); yy = Yh[:, a:b].mean(1)
        row.append("%s c%+.2f" % (e_, np.corrcoef(ZB[m, j], yy[m])[0, 1]))
    pr("   BLOCK %02d-%02d " % (a, b) + " | ".join(row))

def incr(qd):   # qd (nd,24) MW at 180 scale, nan -> 0
    q = np.nan_to_num(qd) * (cap / 180)[:, None]
    tot = np.clip(Nh + q, -cap[:, None], cap[:, None]); q = tot - Nh
    return (q * Yh - K * q * (Nh + q)).sum(1)

hrs = np.zeros(24); hrs[6:] = 1
C = {k: -KM * np.clip(z, -2, 2)[:, None] * hrs[None, :] for k, z in Z.items()}
qb = np.zeros((nd, 24))
for j, (a, b) in enumerate(BLOCKS):
    qb[:, a:b] = -KM * np.clip(ZB[:, j], -2, 2)[:, None]
qb[:, :6] = 0; C["BLOCK"] = qb

pr("3) Increment over the logged book, EUR/day (t). hist = r1+r2 scaled by cap; Tier A: hist t>=2, r3 not worse, r3 ex-top5>0; Tier B: z>=2")
res = []
for k, q in C.items():
    p = incr(q); valid = ~np.isnan(Z[k] if k != "BLOCK" else ZB[:, 0])
    hm = valid & (era != "r3"); lm = valid & (era == "r3")
    th, tl = tstat(p[hm]), tstat(p[lm])
    pl = np.sort(p[lm]); ex5 = pl[:-5].sum()
    mon = pd.Series(p[lm], index=np.array(days)[lm]).groupby(lambda s: s[:7]).mean()
    zb = (th + tl) / np.sqrt(2)
    tierA = th >= 2 and p[lm].mean() >= 0 and ex5 > 0
    tierB = np.sign(th) == np.sign(tl) and zb >= 2
    v = "PASS-A" if tierA else ("PASS-B" if tierB else "KILL")
    pr("   %-6s hist %+7.1f (%+.2f, n%d) r1 %+.1f (%+.2f) r2 %+.1f (%+.2f) | r3 %+7.1f (%+.2f, n%d) ex-top5 %+.0fk | z %+.2f | r3 months %s | %s" % (
        k, p[hm].mean(), th, hm.sum(), p[valid & (era == 'r1')].mean(), tstat(p[valid & (era == 'r1')]),
        p[valid & (era == 'r2')].mean(), tstat(p[valid & (era == 'r2')]), p[lm].mean(), tl, lm.sum(), ex5 / 1e3, zb,
        " ".join("%+.1f" % (x / 1e3) for x in mon.values), v))
    res.append(dict(name=k, K=K, hist=p[hm].mean(), t_hist=th, r3=p[lm].mean(), t_r3=tl, ex5=ex5, z=zb, verdict=v))
pd.DataFrame(res).to_csv(Path(__file__).parent / f"out_fade_K{K}.csv", index=False)
(Path(__file__).parent / f"out_fade_K{K}.txt").write_text("\n".join(out) + "\n")
np.savez(D / "est.npz", days=np.array(days), era=era, **{k: v for k, v in f.items()}, blk=blk, imp=imp)
