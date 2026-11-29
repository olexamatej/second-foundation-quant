"""Score the asymmetric long-cut fix as an increment over the master book.

Flag (pre-registered): walk-forward logistic P(sell) on the hist-consistent gate set ('cons', fingerprint.py), day D is
flagged when p_D >= the 2/3 quantile of p over D-182..D-2 (min 60 days, else no flag).
Linear proxy (2023-01..latest settled): q = clip(0.641*S + 2*shape14 + 80*z*w, +-180) day, 40*z night;
pnl = q*(y + K*q_us - K*q); fix: on flagged days q -> c*q where q > 0.
Re-clear (released curves 04-05..latest, rows from reclear.py): buy-side cap 0.5/0 (b05/b0) or long part of q_live
scaled (q05/q0) on flagged days, for book O (alpha .55 master in task text) and N (master HEAD 2a9c2b4).
"""
import numpy as np, pandas as pd
m = pd.read_parquet("/tmp/sell_anat/hours.parquet"); D = pd.read_parquet("/tmp/sell_anat/days.parquet")
P = pd.read_parquet("/tmp/sell_anat/wfprob.parquet")
R = pd.read_parquet("/tmp/sell_anat/rows2.parquet")


def flag_of(p, win=181, minp=60):
    ps = p.copy(); ps.index = pd.to_datetime(ps.index)
    full = ps.reindex(pd.date_range(ps.index.min(), ps.index.max()))
    thr = full.shift(2).rolling(win, min_periods=minp).quantile(2 / 3)
    f = (full >= thr) & thr.notna() & full.notna()
    f.index = f.index.strftime("%Y-%m-%d")
    return f.reindex(p.index).fillna(False)


FL = {k: flag_of(P[k]) for k in ("cons", "gate_all_noshm")}
FL["cons_q28"] = flag_of(P["cons"], 27, 20)   # POST-HOC sensitivity: 181-day threshold drifts with season (r3 Jun-Sep ~0 flags)
for k, f in FL.items():
    r3f = f[f.index >= "2026-11-23"]
    print(f"flag {k}: r3 flagged days by month", r3f.groupby(r3f.index.str[:7]).sum().astype(int).to_dict(),
          "| P(sell|flag) r3", round(float((D.lab.reindex(r3f.index)[r3f] == "sell").mean()), 3),
          "P(buy|flag) r3", round(float((D.lab.reindex(r3f.index)[r3f] == "buy").mean()), 3))
PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("HIST", "2023-01-01", "2026-11-23"), ("r3", "2026-11-23", "9999"),
       ("r3 04-05..", "2027-04-05", "9999"), ("r3 May-Jun", "2027-05-01", "2027-07-01"), ("OOS 07-01..07-30", "2027-07-01", "2027-07-31"),
       ("post 07-31", "2027-07-31", "9999")]


def st(x):
    x = x.dropna()
    if len(x) < 3 or x.std() == 0:
        return dict(n=len(x), mean=x.mean() if len(x) else np.nan, t=np.nan, ex5=np.nan)
    return dict(n=len(x), mean=x.mean(), t=x.mean() / x.std(ddof=1) * np.sqrt(len(x)),
                ex5=x.drop(x.nlargest(5).index).mean())


def fmt(s):
    return f"n{s['n']:4d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+7.0f}"


m = m[m.groupby("day").y.transform("count") == 24].copy()
S = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
q0 = np.where(m.h < 6, 40 * m.z.fillna(0), 0.641 * S + 2 * m.sh + 80 * m.z.fillna(0) * m.jw)
m["q0"] = np.clip(q0, -180, 180)
out = []
print("===== LINEAR PROXY: increment (EUR/day) of long cut on flagged days vs base book")
for fk, fl in FL.items():
    f = m.day.map(fl).fillna(False).values
    print(f"-- flag {fk}: flagged share by period", {p: round(float(fl[(fl.index >= a) & (fl.index < b)].mean()), 3) for p, a, b in PER[:6]})
    for c in (0.5, 0.0):
        q1 = np.where(f & (m.q0 > 0), c * m.q0, m.q0)
        for K in (0.0195, 0.03):
            d = (q1 * (m.y + K * m.q_us - K * q1) - m.q0 * (m.y + K * m.q_us - K * m.q0)).groupby(m.day).sum()
            print(f"   long x{c} K{K}")
            for p, a, b in PER:
                s = st(d[(d.index >= a) & (d.index < b)]); out.append(dict(src="proxy", flag=fk, c=c, K=K, per=p, **s))
                print(f"      {p:17s} {fmt(s)}")
# sell-day attribution of the proxy fix
f = m.day.map(FL["cons"]).fillna(False).values
q1 = np.where(f & (m.q0 > 0), 0.5 * m.q0, m.q0)
d = (q1 * (m.y + 0.0195 * m.q_us - 0.0195 * q1) - m.q0 * (m.y + 0.0195 * m.q_us - 0.0195 * m.q0)).groupby(m.day).sum()
lab = D.lab.reindex(d.index)
print("\nproxy cons x0.5 K.0195 increment by day label (sum kEUR, HIST / r3):")
for p, a, b in (PER[4], PER[5]):
    x = d[(d.index >= a) & (d.index < b)]
    print(f"   {p}: ", (x.groupby(lab[x.index]).sum() / 1e3).round(0).to_dict())

print("\n===== CURVE RE-CLEAR (k 0.02; 0.0087/0.028 in brackets): increment vs base book on flagged days")
for nm in [c[:-2] for c in R.columns if c.endswith("|q") and c != "OWN|q"]:
    R[nm + "|pnl"] = R[nm + "|q"] * (R.rt - 0.02 * (R[nm + "|q"] - R.q_own) - R[nm + "|cp"])
for base in ("O", "N"):
    b0 = R.groupby("day")[base + "|pnl"].sum()
    print(f"-- base {base}: 04-05.. {fmt(st(b0))} | by label", b0.groupby(D.lab.reindex(b0.index)).mean().round(0).to_dict())
    for fk, fl in FL.items():
        for v in ("b05", "b0", "q05", "q0"):
            fx = R.groupby("day")[base + v + "|pnl"].sum()
            dl = (fx - b0).where(fl.reindex(b0.index).fillna(False), 0.0)
            ks = []
            for k in (0.0087, 0.028):
                pk = lambda nm: (R[nm + "|q"] * (R.rt - k * (R[nm + "|q"] - R.q_own) - R[nm + "|cp"])).groupby(R.day).sum()
                ks.append((pk(base + v) - pk(base)).where(fl.reindex(b0.index).fillna(False), 0.0).mean())
            line = f"   {fk:14s} {base}{v:4s}"
            for p, a, b in PER[6:]:
                s = st(dl[(dl.index >= a) & (dl.index < b)]); out.append(dict(src="reclear", flag=fk, base=base, v=v, per=p, **s))
                line += f" | {p}: {s['mean']:+6.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+6.0f}"
            print(line + f"  [{ks[0]:+.0f}/{ks[1]:+.0f}]")
pd.DataFrame(out).to_csv("/home/dev/projects/personal/second-foundation-quant/research/sell_anatomy/score.csv", index=False)
