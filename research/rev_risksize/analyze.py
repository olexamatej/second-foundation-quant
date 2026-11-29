"""Pre-registered risk-sizing grid (see README) on rows from reclear.py. Usage: analyze.py [k ...]"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

OUT = Path("/home/dev/projects/personal/second-foundation-quant/data/rev_risksize")
R = pd.read_parquet(OUT / "rows.parquet")
Hh = pd.read_parquet(OUT / "hourly.parquet")
KS = [float(x) for x in sys.argv[1:]] or [0.02, 0.0087, 0.028]
R3, FRESH, FRESH_END = "2026-11-23", "2027-08-08", "2027-09-21"
R = R[R.day <= FRESH_END]
LEV = ["L0", "L1", "L2", "L3", "L4"]  # L0 = 12/62, L4 = 8/44 = LIVE


def daily(k):
    out = {}
    for n in LEV + ["LIVEc", "OWN"]:
        q, cp = R[n + "|q"], R[n + "|cp"]
        out[n] = (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()
    return pd.DataFrame(out)


days = sorted(R.day.unique())
cap = pd.Series([180.0 if d >= R3 else 60.0 for d in days], index=days)
g = R.groupby("day")
rz = (g.jz.first().abs() + g.jlz.first().abs()).loc[days]
q50, q67 = rz.quantile(0.5), rz.quantile(2 / 3)

# realised vol of (rt - R_hat_ew), gate-legal: hours with t+1h <= D-1 12:00, last 14 d; ratio to median of the previous 60 d of v14
Hh = Hh.dropna().copy(); Hh["t"] = pd.to_datetime(Hh.delivery_utc, utc=True); Hh["e"] = Hh.rt - Hh.r_hat_ew
e = Hh.set_index("t").e.sort_index()
v14 = {}
for d in pd.date_range("2025-06-01", FRESH_END, tz="UTC"):
    gate = d - pd.Timedelta(hours=12)
    x = e[(e.index + pd.Timedelta(hours=1) <= gate) & (e.index >= gate - pd.Timedelta(days=14))]
    v14[d.strftime("%Y-%m-%d")] = x.std() if len(x) >= 72 else np.nan
v14 = pd.Series(v14)
ref = v14.rolling(60, min_periods=30).median().shift(1)
vr = (v14 / ref).reindex(days)


def path_brake(P, X, brake_col):
    """Path-dependent drawdown brake: trigger on day E if own path PnL over E-6..E-2 < -X*cap/180; brake E..E+2."""
    pnl, trig, pick = {}, {}, {}
    for d in days:
        dt = pd.Timestamp(d)
        win = [pnl[x] for x in pnl if dt - pd.Timedelta(days=6) <= pd.Timestamp(x) <= dt - pd.Timedelta(days=2)]
        trig[d] = len(win) > 0 and sum(win) < -X * cap[d] / 180.0
        active = any(trig.get((dt - pd.Timedelta(days=i)).strftime("%Y-%m-%d"), False) for i in range(3))
        pick[d] = brake_col if active else "L4"
        pnl[d] = P.loc[d, pick[d]]
    return pd.Series(pick)


def lvl_from(l):
    return pd.Series(["L%d" % int(round(x * 4)) for x in l], index=days)


def picks(P):
    return {
        "A50": pd.Series(np.where(rz >= q50, "L4", "L0"), index=days),
        "A67": pd.Series(np.where(rz >= q67, "L4", "L0"), index=days),
        "B50": path_brake(P, 50e3, "L0"),
        "B100": path_brake(P, 100e3, "L0"),
        "C100": pd.Series(np.where(vr > 1.00, "L0", "L4"), index=days),
        "C125": pd.Series(np.where(vr > 1.25, "L0", "L4"), index=days),
        "Acont": lvl_from(np.clip(rz / q67, 0, 1)),
        "B100c": path_brake(P, 100e3, "LIVEc"),
    }


def dd(s):
    c = s.cumsum(); return (c - c.cummax()).min()


def tt(x):
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else 0.0


def ex5(x):
    return x.sort_values().iloc[:-5].mean()


WIN = [("R2a", "2025-07-31", "2026-04-01"), ("R2b@60", "2026-04-01", R3), ("R3H1", R3, "2027-04-01"),
       ("R3H2", "2027-04-01", FRESH), ("HIST", "0", FRESH), ("R3hist", R3, FRESH), ("FRESH", FRESH, "9999")]
sel = lambda s, a, b: s[(s.index >= a) & (s.index < b)]

print(f"days {len(days)} {days[0]}..{days[-1]}; fresh {sum(d >= FRESH for d in days)} d; rz q50 {q50:.3f} q67 {q67:.3f}; vr non-nan {vr.notna().sum()}")
for k in KS:
    P = daily(k)
    if k == KS[0]:
        a = pd.read_parquet(OUT / "rows.parquet").groupby("day").actual.first().loc[P.index]
        print(f"validation OWN re-clear vs actual: corr {np.corrcoef(P.OWN, a)[0,1]:.4f} mean {P.OWN.mean():+.0f} vs {a.mean():+.0f}")
        for n in ("L4", "L0"):
            print(f"level {n}: " + " ".join(f"{w} {sel(P[n], a_, b_).mean():+.0f}" for w, a_, b_ in WIN))
    print(f"\n===== k {k}")
    S = picks(P)
    res = {}
    for name, pk in S.items():
        s = pd.Series([P.loc[d, pk[d]] for d in days], index=days); inc = s - P.L4
        res[name] = (s, inc)
        frac = (pk != "L4").mean(); frf = (sel(pk, FRESH, "9999") != "L4").mean()
        line = [f"{name:6s} nonlive {frac:.0%}/{frf:.0%}"]
        for w, a_, b_ in WIN:
            x = sel(inc, a_, b_); line.append(f"{w} {x.mean():+6.0f} t{tt(x):+5.2f}")
        print(" | ".join(line))
        th, tf = tt(sel(inc, "0", FRESH)), tt(sel(inc, FRESH, "9999"))
        print(f"       ex5 hist {ex5(sel(inc,'0',FRESH)):+.0f} fresh {ex5(sel(inc,FRESH,'9999')):+.0f} | z {(th+tf)/np.sqrt(2):+.2f}")
        for w, a_, b_ in (("R3hist", R3, FRESH), ("FRESH", FRESH, "9999")):
            c, l = sel(s, a_, b_), sel(P.L4, a_, b_)
            print(f"       {w:6s} cand mean {c.mean():+7.0f} sd {c.std():6.0f} SR {c.mean()/c.std():.3f} worst {c.min()/1e3:6.0f}k maxDD {dd(c)/1e3:6.0f}k"
                  f" | LIVE mean {l.mean():+7.0f} sd {l.std():6.0f} SR {l.mean()/l.std():.3f} worst {l.min()/1e3:6.0f}k maxDD {dd(l)/1e3:6.0f}k")
        if k == KS[0]:
            m = sel(inc, R3, "9999"); print("       R3 monthly inc: " + " ".join(f"{a}:{b/1e3:+.1f}" for a, b in m.groupby(m.index.str[:7]).mean().items()))
    if k == KS[0]:
        w = P.L0 - P.L4
        print(f"\nreference WIDE(12/62) − LIVE: hist {sel(w,'0',FRESH).mean():+.0f} t{tt(sel(w,'0',FRESH)):+.2f} | fresh {sel(w,FRESH,'9999').mean():+.0f} t{tt(sel(w,FRESH,'9999')):+.2f}")
        print("reference LIVEc(cap 2/3) − LIVE: hist %+.0f t%+.2f | fresh %+.0f t%+.2f" % (
            sel(P.LIVEc - P.L4, '0', FRESH).mean(), tt(sel(P.LIVEc - P.L4, '0', FRESH)), sel(P.LIVEc - P.L4, FRESH, '9999').mean(), tt(sel(P.LIVEc - P.L4, FRESH, '9999'))))
        # does the tight ladder earn more on big-revision days? (diagnostic, not a selector)
        for lo, hi in ((0, q50), (q50, q67), (q67, 99)):
            dd_ = [d for d in days if lo <= rz[d] < hi]
            x = (P.L4 - P.L0).loc[dd_]
            print(f"LIVE−WIDE by rz [{lo:.2f},{hi:.2f}): n{len(x)} hist {sel(x,'0',FRESH).mean():+.0f} t{tt(sel(x,'0',FRESH)):+.2f} fresh {sel(x,FRESH,'9999').mean():+.0f} (n{len(sel(x,FRESH,'9999'))})")
