"""Round 2 scoring (pre-registered in README "Round 2" before this script was run).

Flag: round-1 'cons' walk-forward logistic P(sell) (14 features chosen on arch/r1/r2 only; fingerprint2.py), flagged
when p_D >= 2/3 quantile of p over D-182..D-2 (min 60 d). Unchanged from round 1 (no re-tuning).
Actions on flagged days only:
  q05  long part of the book x0.5 (round-1 candidate, re-scored on fresh data)
  t05  NEW: positive part of the tilt legs only (shape 2*shape14 + wind jump 80*z*w / 40*z night (+HEAD extra wind/load
       EUR in the re-clear)) x0.5; the S leg and short tilts untouched.
Linear proxy, increment vs base, K 0.0195 / 0.03:
  base A = replayed master market book q0 = clip(0.641*S + 2*shape14 + 80*z*w, +-180) day, 40*z night (S to 2027-09-22)
  base B = logged net q_us (r3 only, to 2027-12-09; = live book, HEAD from 09-11)
Re-clear (reclear2.py rows, 04-05..09-21, k 0.02 [0.0087/0.028]): base N = master HEAD 2a9c2b4 (alpha .60 ew5 8-44).
  .venv/bin/python -I research/sell_anatomy/score2.py > research/sell_anatomy/out_score2.txt
"""
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

m = pd.read_parquet("/tmp/sell_anat2/hours.parquet"); D = pd.read_parquet("/tmp/sell_anat2/days.parquet")
P = pd.read_parquet("/tmp/sell_anat2/wfprob.parquet")
R = pd.read_parquet("/tmp/sell_anat2/rows.parquet")
R = R[R.groupby("day").h.transform("count") == 24]


def flag_of(p, win=181, minp=60):
    ps = p.copy(); ps.index = pd.to_datetime(ps.index)
    full = ps.reindex(pd.date_range(ps.index.min(), ps.index.max()))
    thr = full.shift(2).rolling(win, min_periods=minp).quantile(2 / 3)
    f = (full >= thr) & thr.notna() & full.notna()
    f.index = f.index.strftime("%Y-%m-%d")
    return f.reindex(p.index).fillna(False)


FL = flag_of(P["cons"])
lab = D.lab
print("== cons flag: flagged days, P(sell|flag), P(buy|flag) vs base; AUC sell-vs-buy (mixed dropped)")
for nm, a, b in (("arch", "2023-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"), ("r2", "2025-07-31", "2026-11-23"),
                 ("r3 ..06-30", "2026-11-23", "2027-07-01"), ("OOS 07-01..09-22", "2027-07-01", "2027-09-23"),
                 ("OOS 09-23..12-09", "2027-09-23", "2027-12-10"), ("OOS 07-01..12-09", "2027-07-01", "2027-12-10")):
    f = FL[(FL.index >= a) & (FL.index < b)]; L = lab.reindex(f.index)
    p = P["cons"].reindex(f.index); ob = L.isin(["sell", "buy"]) & p.notna()
    au = roc_auc_score((L[ob] == "sell").astype(int), p[ob]) if ob.sum() > 10 else np.nan
    print(f"  {nm:17s} n {len(f):4d} flagged {int(f.sum()):3d} | P(sell|flag) {(L[f] == 'sell').mean():.3f} base {(L == 'sell').mean():.3f}"
          f" | P(buy|flag) {(L[f] == 'buy').mean():.3f} base {(L == 'buy').mean():.3f} | AUC sell-vs-buy {au:.3f}")
r3f = FL[FL.index >= "2026-11-23"]
print("  r3 flagged days by month:", r3f.groupby(r3f.index.str[:7]).sum().astype(int).to_dict())


def st(x):
    x = x.dropna()
    if len(x) < 3 or x.std() == 0:
        return dict(n=len(x), mean=x.mean() if len(x) else np.nan, t=np.nan, ex5=np.nan)
    return dict(n=len(x), mean=x.mean(), t=x.mean() / x.std(ddof=1) * np.sqrt(len(x)),
                ex5=x.drop(x.nlargest(5).index).mean())


def fmt(s):
    return f"n{s['n']:4d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+7.0f}"


m = m[m.groupby("day").y.transform("count") == 24].copy()
night = m.h < 6
tilt = np.where(night, 40 * m.z.fillna(0), 2 * m.sh + 80 * m.z.fillna(0) * m.jw)
m["tilt"] = tilt
m["q0"] = np.clip(np.where(night, tilt, 0.641 * m.S.fillna(0.0) + tilt), -180, 180)
m["hasS"] = m.groupby("day").S.transform(lambda s: s.notna().mean() > 0.5) | (m.t < pd.Timestamp("2023-07-01", tz="UTC"))
f = m.day.map(FL).fillna(False).values


def act(base, kind):
    if kind == "q05":
        return np.where(f & (base > 0), 0.5 * base, base)
    return base - np.where(f & (m.tilt > 0), 0.5 * m.tilt, 0.0)


PERA = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
        ("r2", "2025-07-31", "2026-11-23"), ("HIST", "2023-01-01", "2026-11-23"), ("r3 ..09-22", "2026-11-23", "2027-09-23"),
        ("r3 May-Jun", "2027-05-01", "2027-07-01"), ("OOS 07-01..09-22", "2027-07-01", "2027-09-23")]
PERB = [("r3 all ..12-09", "2026-11-23", "2027-12-10"), ("r3 May-Jun", "2027-05-01", "2027-07-01"),
        ("OOS 07-01..12-09", "2027-07-01", "2027-12-10"), ("OOS 09-23..12-09", "2027-09-23", "2027-12-10")]
OUT = {}
print("\n===== LINEAR PROXY increment EUR/day (flag cons)")
for kind in ("q05", "t05"):
    for K in (0.0195, 0.03):
        print(f"-- {kind} K {K}")
        ok = m.hasS.values
        q1 = act(m.q0, kind)
        d = pd.Series(np.where(ok, q1 * (m.y + K * m.q_us - K * q1) - m.q0 * (m.y + K * m.q_us - K * m.q0), np.nan)).groupby(m.day.values).sum(min_count=1)
        for p, a, b in PERA:
            s = st(d[(d.index >= a) & (d.index < b)]); OUT[(kind, K, "A", p)] = s
            print(f"   A replay  {p:18s} {fmt(s)}")
        r3 = (m.t >= pd.Timestamp("2026-11-23", tz="UTC")).values
        q1 = act(m.q_us, kind)
        d = pd.Series(np.where(r3, q1 * (m.y + K * m.q_us - K * q1) - m.q_us * m.y, np.nan)).groupby(m.day.values).sum(min_count=1)
        for p, a, b in PERB:
            s = st(d[(d.index >= a) & (d.index < b)]); OUT[(kind, K, "B", p)] = s
            print(f"   B logged  {p:18s} {fmt(s)}")
        if K == 0.0195:
            x = d[d.index >= "2027-07-01"]
            print("     B OOS 07-01..12-09 by label (sum kEUR):", (x.groupby(lab.reindex(x.index)).sum() / 1e3).round(1).to_dict())

print("\n===== CURVE RE-CLEAR increment EUR/day vs N (HEAD), flag cons; k 0.02 [k 0.0087 / 0.028 mean]")


def dp(nm, k):
    return (R[nm + "|q"] * (R.rt - k * (R[nm + "|q"] - R.q_own) - R[nm + "|cp"])).groupby(R.day).sum()


b0 = dp("N", 0.02)
print("base N by window:", {w: round(b0[(b0.index >= a) & (b0.index < b)].mean()) for w, a, b in
                            (("04-05..09-21", "2027-04-05", "9999"), ("OOS 07-01..09-21", "2027-07-01", "9999"))},
      "| N on sell days 04-05..: ", round(b0[lab.reindex(b0.index) == "sell"].mean()),
      " OOS sell:", round(b0[(lab.reindex(b0.index) == "sell") & (b0.index >= "2027-07-01")].mean()))
WR = [("04-05..09-21", "2027-04-05", "9999"), ("May-Jun", "2027-05-01", "2027-07-01"), ("OOS 07-01..09-21", "2027-07-01", "9999")]
fl = FL.reindex(b0.index).fillna(False)
for v in ("q05", "t05", "b05"):
    dl = (dp("N" + v, 0.02) - b0).where(fl, 0.0)
    oth = [((dp("N" + v, k) - dp("N", k)).where(fl, 0.0)).mean() for k in (0.0087, 0.028)]
    line = f"  N{v}:"
    for w, a, b in WR:
        s = st(dl[(dl.index >= a) & (dl.index < b)]); OUT[(v, 0.02, "RC", w)] = s
        line += f" | {w}: {s['mean']:+6.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+6.0f}"
    print(line + f"  [{oth[0]:+.0f}/{oth[1]:+.0f}]")
    print("      by label (sum kEUR, 04-05..):", (dl.groupby(lab.reindex(dl.index)).sum() / 1e3).round(1).to_dict())
    # oracle: same action on exactly the sell days
    orc = (dp("N" + v, 0.02) - b0)
    L = lab.reindex(orc.index)
    print(f"      oracle per sell day {orc[L == 'sell'].mean():+.0f}, per buy day {orc[L == 'buy'].mean():+.0f}, per mixed {orc[L == 'mixed'].mean():+.0f}")

print("\n===== Tier check (proxy hist = A HIST K .0195; live = re-clear 04-05..09-21)")
for v in ("q05", "t05"):
    h, l = OUT[(v, 0.0195, "A", "HIST")], OUT[(v, 0.02, "RC", "04-05..09-21")]
    z = (h["t"] + l["t"]) / np.sqrt(2)
    tA = h["t"] >= 2 and l["mean"] >= 0 and l["ex5"] > 0
    print(f"  {v}: hist {h['mean']:+.0f} t{h['t']:+.2f} | live {l['mean']:+.0f} t{l['t']:+.2f} ex5 {l['ex5']:+.0f} | "
          f"Tier A {'PASS' if tA else 'FAIL'} | Tier B z {z:+.2f} {'PASS' if z >= 2 else 'FAIL'}")

print("\n===== CONTROLS for t05 (not candidates): unconditional (every day), placebo flag (D-7 shift), dose t0")
FLp = FL.copy(); FLp.index = (pd.to_datetime(FLp.index) + pd.Timedelta(days=7)).strftime("%Y-%m-%d"); FLp = FLp.reindex(FL.index).fillna(False)
f_save = f.copy()
for nm, fx in (("uncond", np.ones(len(m), bool)), ("placebo D-7", m.day.map(FLp).fillna(False).values)):
    f = fx; q1 = act(m.q0, "t05"); K = 0.0195
    d = pd.Series(np.where(m.hasS.values, q1 * (m.y + K * m.q_us - K * q1) - m.q0 * (m.y + K * m.q_us - K * m.q0), np.nan)).groupby(m.day.values).sum(min_count=1)
    q1 = act(m.q_us, "t05"); r3 = (m.t >= pd.Timestamp("2026-11-23", tz="UTC")).values
    e = pd.Series(np.where(r3, q1 * (m.y + K * m.q_us - K * q1) - m.q_us * m.y, np.nan)).groupby(m.day.values).sum(min_count=1)
    print(f"  proxy t05 {nm:12s}: HIST {fmt(st(d[d.index < '2026-11-23']))} | B OOS 07-01..12-09 {fmt(st(e[e.index >= '2027-07-01']))}")
f = f_save
for nm, msk in (("uncond", pd.Series(True, index=b0.index)), ("placebo D-7", FLp.reindex(b0.index).fillna(False))):
    dl = (dp("Nt05", 0.02) - b0).where(msk, 0.0)
    print(f"  re-clear Nt05 {nm:12s}: 04-05..09-21 {fmt(st(dl))} | OOS {fmt(st(dl[dl.index >= '2027-07-01']))}")
dl = (dp("Nt0", 0.02) - b0).where(fl, 0.0)
print(f"  re-clear Nt0 (dose x0) cons flag: 04-05..09-21 {fmt(st(dl))} | OOS {fmt(st(dl[dl.index >= '2027-07-01']))}")
pd.to_pickle(OUT, "/tmp/sell_anat2/score2.pkl")
