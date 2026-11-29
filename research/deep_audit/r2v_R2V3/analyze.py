import pickle, sys, numpy as np, pandas as pd
recs, H = pickle.load(open("/tmp/r2v_R2V3/recs.pkl", "rb"))
F = pickle.load(open("/tmp/r2v_R2V3/fills.pkl", "rb"))
s = H.s.to_numpy(); real = H.real.to_numpy(); na = H.net_act.to_numpy()
day = H.index.floor("D")
spread_slope = np.polyfit(s, (H.real - 0).to_numpy() * 0 + (pd.Series(real, index=H.index)).to_numpy(), 1)  # placeholder
def nw_t(x, L=5):
    x = np.asarray(x, float); n = len(x); m = x.mean(); e = x - m
    v = e @ e / n
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n
    return m / np.sqrt(v / n)
def daily(key, K, g):
    n, pb = F[key]
    pnl = n * (real - K * (n - na) - g * s - pb)
    return pd.Series(pnl, index=H.index).groupby(day).sum()
def blocks(d):
    b = {"Aug-Oct": ("2025-07-31", "2025-10-31"), "Nov-Jan": ("2025-11-01", "2026-01-31"), "Feb-Apr": ("2026-02-01", "2026-04-30")}
    return {k: d[(d.index >= pd.Timestamp(a, tz="UTC")) & (d.index <= pd.Timestamp(z, tz="UTC"))].mean() for k, (a, z) in b.items()}
def dstats(d):
    ex5 = d.drop(d.nlargest(5).index).sum()
    bl = blocks(d)
    return dict(mean=d.mean(), t=nw_t(d), ex5=ex5, pos=(d > 0).mean(), **{k: v for k, v in bl.items()})
# crowd slope / spread slope for gamma calibration
spread = H.real.to_numpy() - np.array([0.0]*len(H))
cs = np.polyfit(s, H.crowd.fillna(0).to_numpy(), 1)[0]
KS = (0.0075, 0.0195, 0.029)
G = {"x1 (g0)": 0.0, "x2 lin (g.31)": 0.31, "x3 0.68dmg (g.42)": 0.42, "x3 lin (g.62)": 0.62, f"x3 br (g{0.029*2*cs:.2f})": 0.029 * 2 * cs}
print(f"days {day.nunique()} hours {len(H)}; crowd~Ŝ slope {cs:.1f} MW/€ -> br gamma(x3) {0.029*2*cs:.2f}")
mode = sys.argv[1] if len(sys.argv) > 1 else "all"
rows = []
for flat in (False, True):
    for gname, g in G.items():
        for K in KS:
            b60 = daily(("base", 60, flat if False else False), K, g)  # reference: live rule at Qmax 60
            for cap in (60, 90, 120, 180):
                d = daily(("base", cap, flat), K, g)
                dd = d - b60
                st = dstats(dd)
                rows.append(dict(rule="flat" if flat else "prop", world=gname, K=K, Qmax=cap, mean=d.mean(),
                                 p5=d.quantile(0.05), worst=d.min(), cvar5=d[d <= d.quantile(0.05)].mean(),
                                 d_vs60=st["mean"], t=st["t"], ex5=st["ex5"], pos=st["pos"],
                                 bAO=st["Aug-Oct"], bNJ=st["Nov-Jan"], bFA=st["Feb-Apr"]))
R = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
R.to_csv("/tmp/r2v_R2V3/qmax.csv", index=False)
fmt = R.copy()
for c in ["mean", "p5", "worst", "cvar5", "d_vs60", "ex5", "bAO", "bNJ", "bFA"]:
    fmt[c] = (fmt[c] / 1e3).round(1)
fmt["t"] = fmt.t.round(2); fmt["pos"] = fmt.pos.round(2)
print("(k€; d_vs60 etc. = paired Δ vs live rule at Qmax 60, same K and world)")
print(fmt.to_string(index=False))
# variants
print("\nVARIANTS (prop rule), Δ vs baseline at same cap, K and world")
vr = []
for v in ["V1", "V2", "V3", "V4", "V5x1", "V6x1", "V5x3", "V6x3"]:
    for cap in (60, 180):
        for gname, g in G.items():
            if cap == 60 and g != 0.0:
                continue
            for K in KS:
                base = daily(("base", cap, False), K, g)
                alt = daily(("base", cap // 2, False), K, g) if v == "V4" and cap == 180 else (
                    None if v == "V4" else daily((v, cap, False), K, g))
                if alt is None:  # V4 at 60 = cap 30: not computed
                    continue
                st = dstats(alt - base)
                vr.append(dict(v=v, cap=cap, world=gname, K=K, d=st["mean"], t=st["t"], ex5=st["ex5"] / 1e3, pos=st["pos"],
                               bAO=st["Aug-Oct"], bNJ=st["Nov-Jan"], bFA=st["Feb-Apr"]))
V = pd.DataFrame(vr).round(2)
print(V.to_string(index=False))
V.to_csv("/tmp/r2v_R2V3/variants.csv", index=False)
