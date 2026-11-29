"""R2V2 stage 2: variants as per-hour selections from the three re-cleared books (build.py output).
PnL_hour = n·(realised − K·(n − net_act) − p_clear), K = 0.0195 (also 0.0087 / 0.028 for robustness).
Run: .venv/bin/python -I research/deep_audit/r2v_R2V2/analyse.py
"""
import sys
import numpy as np, pandas as pd
H = pd.read_pickle("/tmp/r2v_R2V2/hours.pkl")
F = pd.read_pickle("/tmp/r2v_R2V2/outlook.pkl")
SH = pd.read_pickle("/tmp/r2v_R2V2/shat.pkl")
KS = (0.0195, 0.0087, 0.028)
BLK = [("Aug-Oct", "2025-07-31", "2025-10-31"), ("Nov-Jan", "2025-11-01", "2026-01-31"), ("Feb-Apr", "2026-02-01", "2026-04-25")]
NIGHT = H.hour < 6

def pnl(tag, cap, k):
    n = H[f"n_{tag}{cap}"]; p = H[f"p_{tag}{cap}"].fillna(0)
    return n * (H.real - k * (n - H.net_act) - p)

def nw_t(x):
    x = np.asarray(x, float); n = len(x); m = x.mean(); e = x - m
    L = int(np.floor(4 * (n / 100) ** (2 / 9)))
    v = e @ e / n + sum(2 * (1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return m / np.sqrt(v / n) if v > 0 else np.nan

def stats(dh):
    d = dh.groupby(H.day).sum()
    ex5 = d.drop(d.nlargest(5).index)
    blk = []
    for _, a, b in BLK:
        x = d[(d.index >= a) & (d.index <= b)]
        blk.append(x.mean())
    nz = d[d.abs() > 1e-9]
    return dict(mean=d.mean(), t=nw_t(d.to_numpy()), tot=d.sum(), ex5=ex5.sum(), ex5m=ex5.mean(),
                win=(nz > 0).mean() if len(nz) else np.nan, nz=len(nz), blk=blk, n=len(d))

def row(name, dh):
    s = stats(dh)
    sg = sum(np.sign(b) == np.sign(s["mean"]) for b in s["blk"])
    return (f"| {name} | {s['mean']:+,.0f} | {s['t']:+.2f} | {s['tot']/1e3:+,.0f}k | {s['ex5']/1e3:+,.0f}k | "
            f"{s['win']:.2f} ({s['nz']}) | " + " / ".join(f"{b:+,.0f}" for b in s["blk"]) + f" | {sg}/3 |")

HDR = "| variant | Δ €/d | NW t | total | ex-top-5 total | share Δ>0 (days Δ≠0) | blocks Aug-Oct / Nov-Jan / Feb-Apr €/d | same-sign blocks |\n|---|---|---|---|---|---|---|---|"

# ---- day features (ex-ante: gate-time outlook for D; thresholds from pre-R2 days 2025-01-01..07-30)
f = F[(F.index.hour >= 6)]
fd = f.groupby(f.index.floor("D")).mean()
fd["share"] = fd.wind_fc / fd.load_fc
wall = F.wind_fc.groupby(F.index.floor("D")).mean()
fd["anom"] = (wall - wall.shift(1).rolling(14, min_periods=7).mean()).reindex(fd.index)
fd["aanom"] = fd.anom.abs()
fd["rel_sd"] = fd.wind_sd / fd.wind_fc.clip(lower=500)
s6 = SH[pd.to_datetime(SH.index).hour >= 6]
sd = pd.DataFrame({"sbar": s6.s_final.groupby(pd.to_datetime(s6.index).floor("D")).mean(),
                   "abar": s6.s_final.abs().groupby(pd.to_datetime(s6.index).floor("D")).mean(),
                   "v2bar": s6.s_v2.groupby(pd.to_datetime(s6.index).floor("D")).mean()})
sd["asbar"] = sd.sbar.abs()
sd["agree_h"] = (np.sign(s6.s_final) == np.sign(s6.s_v2)).groupby(pd.to_datetime(s6.index).floor("D")).mean()
fd = fd.join(sd, how="outer")
fd.index = fd.index.strftime("%Y-%m-%d")
pre = fd[(fd.index >= "2025-01-01") & (fd.index < "2025-07-31")]

def daymask(col, q, hi=True):
    th = pre[col].quantile(q)
    m = (fd[col] >= th) if hi else (fd[col] <= th)
    return H.day.map(m).fillna(False).astype(bool).to_numpy(), th

def run(cap, k, out):
    F_, Hh, X = pnl("f", cap, k), pnl("h", cap, k), pnl("x", cap, k)
    base = F_.where(~NIGHT, 0.0)
    def V(sel_f=None, sel_h=None, sel_x=None):  # hour-level choice; default = baseline
        v = base.copy()
        for sel, src in ((sel_f, F_), (sel_h, Hh), (sel_x, X)):
            if sel is not None:
                v = v.where(~sel, src)
        return v
    zero = lambda m: base.where(~m, 0.0)
    bd = base.groupby(H.day).sum()
    out.append(f"\n### cap {cap} MW, K {k}\nBaseline re-cleared (REPLAY, live book H13 + nonight): {bd.mean():+,.0f} €/d, NW t {nw_t(bd):+.2f}, "
               f"{len(bd)} days; logged FILLS same hours {H.pnl_log.where(~NIGHT,0).groupby(H.day).sum().mean():+,.0f} €/d "
               f"(FILLS include the nights that were actually traded before nonight: all-hours logged {H.pnl_log.groupby(H.day).sum().mean():+,.0f}).\n")
    out.append("**(1) hour blocks** (REPLAY)\n\n" + HDR)
    hr = H.hour
    out.append(row("re-enable 00–05", V(sel_f=NIGHT) - base))
    for nm, hs in (("cut 19–23", range(19, 24)), ("cut 06–10", range(6, 11)), ("cut 11–16", range(11, 17)), ("cut 17–19", range(17, 20)),
                   ("cut 20–23", range(20, 24)), ("cut 17–23", range(17, 24))):
        out.append(row(nm, zero(hr.isin(hs)) - base))
    out.append("\n**(2) wind days** (REPLAY; day flags from gate-time outlook, threshold = pre-R2 (2025-01..07-30) tercile)\n\n" + HDR)
    for col, nm in (("wind_fc", "W1 wind fc level top⅓"), ("share", "W2 wind/load share top⅓"),
                    ("aanom", "W3 |wind fc − 14d mean| top⅓"), ("rel_sd", "W4 forecaster spread top⅓")):
        m, th = daymask(col, 2 / 3)
        mm = pd.Series(m, index=H.index) & ~NIGHT
        bw = base.where(mm, 0).groupby(H.day).sum(); bn = base.where(~mm, 0).groupby(H.day).sum()
        nd = H[m].day.nunique()
        out.append(f"| *{nm}* (th {th:.3g}; {nd} R2 days) baseline on flagged days {bw[bw.index.isin(H[m].day)].mean():+,.0f} €/d vs other days {bn[~bn.index.isin(H[m].day)].mean():+,.0f} | | | | | | | |")
        out.append(row(f"{nm}: half", V(sel_h=mm) - base))
        out.append(row(f"{nm}: abstain", zero(mm) - base))
        out.append(row(f"{nm}: flip", V(sel_x=mm) - base))
    out.append("\n**(3) low confidence** (REPLAY; threshold = pre-R2 tercile)\n\n" + HDR)
    for col, nm, hi in (("asbar", "C1 |mean Ŝ| bottom⅓", False), ("abar", "C1b mean |Ŝ| bottom⅓", False),
                        ("agree_h", "C2 sign(Ŝ)=sign(Ŝ_v2) share bottom⅓", False)):
        m, th = daymask(col, 1 / 3, hi=hi)
        mm = pd.Series(m, index=H.index) & ~NIGHT
        out.append(f"| *{nm}* (th {th:.3g}; {H[m].day.nunique()} R2 days) | | | | | | | |")
        out.append(row(f"{nm}: half", V(sel_h=mm) - base))
        out.append(row(f"{nm}: abstain", zero(mm) - base))
    m2 = (np.sign(H.day.map(fd.sbar)) != np.sign(H.day.map(fd.v2bar))).to_numpy()
    mm = pd.Series(m2, index=H.index) & ~NIGHT
    out.append(f"| *C3 sign(mean Ŝ) ≠ sign(mean Ŝ_v2)* ({H[m2].day.nunique()} R2 days) | | | | | | | |")
    out.append(row("C3: half", V(sel_h=mm) - base))
    out.append(row("C3: abstain", zero(mm) - base))
    return base, F_

out = ["# R2V2 raw output (analyse.py)\n"]
per_hour = {}
for cap in (60, 180):
    for k in KS:
        if k != 0.0195 and "--allk" not in sys.argv:
            continue
        base, F_ = run(cap, k, out)
        if k == 0.0195:
            per_hour[cap] = F_
# per-hour keep/cut table: value of trading hour h (Ŝ book) vs not, per day
out.append("\n### per-hour keep/cut table (REPLAY, K 0.0195): €/d of trading the hour (book f) vs not; FILLS = logged €/d on days the hour was traded\n")
out.append("| hour UTC | 60 MW €/d | t | Aug-Oct / Nov-Jan / Feb-Apr | 180 MW €/d | t | blocks 180 | FILLS €/d (days) |\n|---|---|---|---|---|---|---|---|")
for h in range(24):
    cells = []
    for cap in (60, 180):
        x = per_hour[cap].where(H.hour == h, 0.0)
        s = stats(x)
        cells.append(f"{s['mean']:+,.0f} | {s['t']:+.2f} | " + " / ".join(f"{b:+,.0f}" for b in s["blk"]))
    lg = H[(H.hour == h) & (H.net_act != 0) | (H.hour == h) & (H.pnl_log != 0)]
    out.append(f"| {h:02d} | {cells[0]} | {cells[1]} | {lg.pnl_log.sum()/max(1,lg.day.nunique()):+,.0f} ({lg.day.nunique()}) |")
open("/tmp/r2v_R2V2/out.md", "w").write("\n".join(out))
print("\n".join(out))
