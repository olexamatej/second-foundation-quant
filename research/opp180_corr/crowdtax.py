"""Where is the field collectively wrong, and is it gate-legally exploitable on top of our live book?
1) block x month: mean spread, field implied net MW (month regression on block sums), field EUR/day by block.
2) candidates: fade the field's block net estimated from krejzac team PnL up to D-2 (rolling window), and fade the
   field's implied day level (sum implied_avg_mw, lag 2). Increment over our actual book q0 (krejzac our_net_mwh):
   y0 = s + K*q0_actual (own impact out), book qb = q0 (r3) or 3*q0 (60 MW era scaled to 180),
   incr = pnl(clip(qb+dq)) - pnl(qb), pnl(q) = q*(y0 - K*q).  -> out_crowdtax.txt"""
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from load import load, US, DAYS; import feats as F
S, Q0, P, M = load()
r3 = M.index[M.cap == 180]; e60 = M.index[M.cap == 60]
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
fld = P.drop(columns=US).sum(axis=1)
fb = F.build(S, S.index, with_fc=False); BK = [k for k in fb if k.startswith("blk_")]
XB = F.X(S, S.index, {k: fb[k] for k in BK + ["mom7"]})
# 1) block x month table (r3)
p("== r3 block x month: mean spread EUR/MWh | field net MW (blocks+mom7 month OLS) | field attributed k EUR/day")
mon = r3.str[:7]
p(f"{'month':8s} " + " ".join(f"{b[4:]:>22s}" for b in BK))
for m in sorted(set(mon)):
    d = r3[mon == m]; be, tt, _ = F.ols(XB.loc[d], fld.loc[d].values)
    cells = []
    for i, b in enumerate(BK):
        hs = list(F.BLK[b[4:]]); ms = S.loc[d, hs].values.mean()
        cells.append(f"{ms:+6.1f} {be[i]:+6.0f} {be[i]*XB.loc[d, b].mean()/1e3:+6.1f}")
    p(f"{m:8s} " + " ".join(f"{c:>22s}" for c in cells))
# same in the 60 MW era by quarter for context
p("\n60 MW era by quarter (same columns)")
q = pd.PeriodIndex(pd.to_datetime(e60), freq="Q").astype(str)
for m in sorted(set(q)):
    d = e60[q == m]; be, tt, _ = F.ols(XB.loc[d], fld.loc[d].values)
    p(f"{m:8s} " + " ".join(f"{S.loc[d, list(F.BLK[b[4:]])].values.mean():+6.1f} {be[i]:+6.0f} {be[i]*XB.loc[d, b].mean()/1e3:+6.1f}".rjust(22) for i, b in enumerate(BK)))

# field implied day level (sum of krejzac implied_avg_mw over 20 teams)
imp = {}
for f in sorted(DAYS.glob("*.json")):
    d = json.loads(f.read_text()); imp[d["day"]] = sum((t.get("implied_avg_mw") or 0) for t in d["teams"] if t["team_name"] != US)
imp = pd.Series(imp).reindex(S.index)
p("\nfield implied level (sum implied_avg_mw ex us) mean by month r3: " + " ".join(f"{m[2:]} {v:+.0f}" for m, v in imp.loc[r3].groupby(r3.str[:7]).mean().items()))
p("corr(field implied level_d, day mean spread_d) r3 %.2f; corr(level_{d-2}, spread_d) r3 %.2f, 60MW %.2f" % (
    imp.loc[r3].corr(S.mean(axis=1).loc[r3]), imp.shift(2).loc[r3].corr(S.mean(axis=1).loc[r3]),
    imp.shift(2).loc[e60].corr(S.mean(axis=1).loc[e60])))

# rolling block-net estimate ending D-2 (gate-legal), window W days
def roll_block(W):
    out_ = pd.DataFrame(np.nan, index=S.index, columns=BK); idx = list(S.index)
    for i in range(W + 2, len(idx)):
        tr = idx[i - 2 - W + 1: i - 1]       # days up to D-2 inclusive
        if M.cap.loc[tr[0]] != M.cap.loc[idx[i]]: continue
        be, _, _ = F.ols(XB.loc[tr], fld.loc[tr].values); out_.iloc[i] = be[:len(BK)]
    return out_

def incr(dq, days, K):
    q0 = Q0.loc[days].values; s = S.loc[days].values
    qb = q0 * (180 / M.cap.loc[days].values[:, None]); y0 = s + K * q0
    qn = np.clip(qb + dq, -180, 180)
    return ((qn * (y0 - K * qn)) - (qb * (y0 - K * qb))).sum(1)

def stat(x):
    x = pd.Series(x).dropna(); t = x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0
    ex5 = x.drop(x.abs().nlargest(5).index).sum()
    return x.mean(), t, ex5, len(x)

def report(name, dq_all):
    p(f"\n-- {name}")
    for K in (0.0195, 0.03):
        rs = []
        for lab, days in (("hist60", e60), ("r3", r3), ("r3 MJ", r3[r3 >= "2027-05-01"])):
            d = [x for x in days if not np.isnan(dq_all.loc[x]).all()]
            v = pd.Series(incr(np.nan_to_num(dq_all.loc[d].values), d, K), index=d); rs.append(stat(v))
        z = (rs[0][1] + rs[1][1]) / np.sqrt(2)
        p(f"   K {K}: " + " | ".join(f"{l} {m:+6.0f}/d t {t:+.2f} ex5 {e/1e3:+.0f}k n{n}" for l, (m, t, e, n) in zip(("hist60", "r3", "r3MJ"), rs)) + f" | zB {z:+.2f}")

p("\n== candidates: increments over our actual book (EUR/day, t, ex-top-5 sum)")
for W in (28, 56):
    RB = roll_block(W)
    for a in (0.02, 0.05):
        dq = pd.DataFrame(0.0, index=S.index, columns=range(24))
        for b in BK:
            for h in F.BLK[b[4:]]: dq[h] = (-a * RB[b]).values
        dq.loc[RB.isna().any(axis=1)] = np.nan
        report(f"fade field block net (OLS W{W} ending D-2) a={a} MW/MW", dq)
for a in (0.02, 0.05):
    dq = pd.DataFrame(np.repeat((-a * imp.shift(2)).values[:, None], 24, 1), index=S.index, columns=range(24))
    report(f"fade field implied level lag2 a={a}", dq)
RB = roll_block(28)
for a in (0.05, 0.1):
    dq = pd.DataFrame(0.0, index=S.index, columns=range(24))
    for h in F.BLK["solar"]: dq[h] = (-a * RB["blk_solar"]).values
    dq.loc[RB.isna().any(axis=1)] = np.nan
    report(f"fade field SOLAR-block net only (W28, D-2) a={a}", dq)
# trailing residual (crowd pressure) tilt: residual component of spread, mean over days D-15..D-2, per hour and all-day
res = {}
for f in sorted(DAYS.glob("*.json")):
    js = json.loads(f.read_text())
    res[js["day"]] = [((h.get("spread_components_eur_mwh") or {}).get("residual", np.nan)) for h in sorted(js["hours"], key=lambda h: h["hour_utc"])]
R = pd.DataFrame(res).T.reindex(S.index).astype(float)
p("\nresidual component coverage: " + ", ".join(f"cap{int(c)} {R.loc[M.index[M.cap == c]].notna().mean().mean():.2f}" for c in (60, 180)))
lvl = R.mean(axis=1).shift(2).rolling(14, min_periods=7).mean()
for c in (1.0, 2.0):
    dq = pd.DataFrame(np.repeat((c * lvl).values[:, None], 24, 1), index=S.index, columns=range(24))
    report(f"trailing 14d residual level tilt (D-2) {c} MW/EUR all-day", dq)
open(__file__.rsplit("/", 1)[0] + "/out_crowdtax.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out))
