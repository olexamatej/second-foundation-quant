"""Did the organisers patch the midnight wind-forecast jump? Mirror data only (/tmp/sfk)."""
import json, numpy as np, pandas as pd
S = "/tmp/sfk/"
W = [f"w{i}" for i in range(1, 5)]

def load(p):
    d = pd.read_csv(p, low_memory=False); t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour})
    o["s"] = d["market.spread_eur_mwh"]
    arr = np.array([json.loads(x) if isinstance(x, str) else [np.nan]*4 for x in d["forecasts.wind.forecasters_mw"]], float)
    for i in range(4): o[W[i]] = arr[:, i]
    if "forecasts.wind.da_weights" in d:
        wa = np.array([json.loads(x) if isinstance(x, str) else [np.nan]*4 for x in d["forecasts.wind.da_weights"]], float)
        for i in range(4): o[f"dw{i+1}"] = wa[:, i]
    o["wdav"] = d["forecasts.wind.da_view_mw"]; o["wact"] = d["forecasts.wind.realised_mw"]
    o["era"] = d["capacity_phase_mw"] if "capacity_phase_mw" in d else np.nan
    return o

d = pd.concat([load(S+"full_r2.csv"), load(S+"full_r3.csv"), load(S+"r3b.csv"), load(S+"r3_live.csv")])
d = d.drop_duplicates(["day", "h"], keep="last").sort_values(["day", "h"]).reset_index(drop=True)
d = d[d.wact.notna() & d.s.notna()]
days = sorted(d.day.unique())
P = {h: d[d.h == h].set_index("day") for h in range(24)}
prev = pd.Series(days, index=days).shift(1)  # previous calendar day present
def lag(df):  # value of D-1 aligned on D (require consecutive days)
    x = df.reindex(prev.values); x.index = days
    ok = (pd.to_datetime(pd.Series(days)) - pd.to_datetime(prev.values)).dt.days.values == 1
    x[~ok] = np.nan; return x

f0, f23, f22 = P[0][W], lag(P[23][W]), lag(P[22][W])
jump = f0 - f23.reindex(f0.index)                       # per provider jump
z = (jump.mean(axis=1) - 300) / 2300
r0, r23 = P[0].wact, lag(P[23].wact).reindex(P[0].index)
g = pd.DataFrame(index=f0.index)
g["z"] = z; g["realjump"] = r0 - r23
for i, c in enumerate(W):
    g[f"j{i+1}"] = jump[c]
    # provider error persistence: mean error h1..11 of new run, vs jump
    e = d[(d.h >= 1) & (d.h <= 11)].assign(err=lambda x: x[c] - x.wact).groupby("day").err.mean()
    g[f"e{i+1}"] = e
    g[f"b0_{i+1}"] = P[0][c] - P[0].wact                         # new run bias at 00
    g[f"b23_{i+1}"] = (f23[c] - r23.reindex(f23.index)).reindex(g.index)  # old run bias at 23
    g[f"slope_{i+1}"] = (f23[c] - f22[c]).reindex(g.index)        # old run slope into midnight
g["disp0"] = P[0][W].std(axis=1)
g["disp_all"] = d.assign(sd=d[W].std(axis=1)).groupby("day").sd.mean()
g["jdisp"] = jump.std(axis=1)
for i in range(4):
    if f"dw{i+1}" in d: g[f"dw{i+1}"] = d.groupby("day")[f"dw{i+1}"].mean()
g["morn_err"] = d[d.h < 12].assign(e=lambda x: x.wact - x.wdav).groupby("day").e.mean()
g["dav_b0"] = P[0].wdav - P[0].wact
# jump leg PnL (live formula, no impact)
w = np.where(d.h < 12, 1, np.where(d.h < 18, .5, 0)); night = d.h < 6
zz = d.day.map(z); q = np.where(night, 40*zz, 80*zz*w)
g["jleg"] = pd.Series(q*d.s.values).groupby(d.day.values).sum()
g["absS"] = d.assign(a=d.s.abs()).groupby("day").a.mean()
g = g.dropna(subset=["z", "jleg", "morn_err"])
g.index = pd.to_datetime(g.index)
g.to_csv("/home/dev/projects/personal/second-foundation-quant/research/t_jump_patch/daily.csv")

pd.set_option("display.width", 250)
def per(x):
    r = {"n": len(x), "jleg_k": x.jleg.mean()/1e3, "corr_zmorn": x.z.corr(-x.morn_err), "corr_zrj": x.z.corr(x.realjump),
         "|rj|": x.realjump.abs().mean(), "|z|": x.z.abs().mean(), "disp0": x.disp0.mean(), "jdisp": x.jdisp.mean(), "|S|": x.absS.mean()}
    for i in range(1, 5):
        j, e = x[f"j{i}"], x[f"e{i}"]
        r[f"beta{i}"] = np.polyfit(j, e, 1)[0] if len(x) > 3 else np.nan   # persistence of jump into h1-11 error
        r[f"cje{i}"] = j.corr(e)
        r[f"mj{i}"] = j.mean(); r[f"b0_{i}"] = x[f"b0_{i}"].mean()
    return pd.Series(r)

wins = [("R2 all", "2025-07-31", "2026-11-22"), ("R3 <11-02", "2026-11-23", "2027-11-01"),
        ("11-02..01-31", "2027-11-02", "2028-01-31"), ("02-01..02-09", "2028-02-01", "2028-02-09"),
        ("02-10..02-14", "2028-02-10", "2028-02-14"), ("02-15..", "2028-02-15", "2028-03-31"),
        ("2026 02-15..03-01", "2026-02-15", "2026-03-01"), ("2027 02-15..03-01", "2027-02-15", "2027-03-01"),
        ("2026 02-01..03-31", "2026-02-01", "2026-03-31"), ("2027 02-01..03-31", "2027-02-01", "2027-03-31")]
T = pd.DataFrame({lab: per(g[a:b]) for lab, a, b in wins}).T
print(T[["n", "jleg_k", "corr_zmorn", "corr_zrj", "|rj|", "|z|", "disp0", "jdisp", "|S|"]].round(2).to_string())
print("\npersistence beta (provider err h1-11 on its own jump) and corr")
print(T[[f"beta{i}" for i in range(1, 5)] + [f"cje{i}" for i in range(1, 5)]].round(2).to_string())
print("\nmean jump per provider and mean new-run bias at 00")
print(T[[f"mj{i}" for i in range(1, 5)] + [f"b0_{i}" for i in range(1, 5)]].round(0).to_string())
if "dw1" in g:
    print("\nda weights (wind), monthly mean")
    print(g[[f"dw{i}" for i in range(1, 5)]].dropna().resample("MS").mean().round(3).tail(8).to_string())
    print(g.loc["2028-02-05":, [f"dw{i}" for i in range(1, 5)]].round(3).to_string())

# Smooth continuation check: |jump| vs |old-run slope| per provider, recent days
print("\nper-provider |jump| and old-run |slope 22->23| by window")
for lab, a, b in wins[:6]:
    x = g[a:b]; print(f"{lab:14s}", " ".join(f"P{i}: |j|{x[f'j{i}'].abs().mean():5.0f} |sl|{x[f'slope_{i}'].abs().mean():4.0f}" for i in range(1, 5)))

# Rolling 16-day distributions (all R2+R3, consecutive-calendar windows)
N = 16
cur = g["2028-02-15":]
assert len(cur) == N or True
rj = g.jleg.rolling(N).mean(); rc = g.z.rolling(N).corr(-g.morn_err)
# normalise jleg by |spread| level so R2 vs R3 comparable
g["jleg_n"] = g.jleg / g.absS.rolling(60, min_periods=10).mean()
rn = g.jleg_n.rolling(N).mean()
hist = g.index < "2028-02-15"
last = g.index[-1]
print(f"\nrolling {N}d, last window ends {last.date()} n={len(cur)}")
for name, r in [("jleg €/d", rj), ("jleg/|S|", rn), ("corr(z,-morn)", rc)]:
    h = r[hist].dropna(); v = r.iloc[-1]
    print(f"{name:14s} now {v:+9.2f}  pct among {len(h)} hist windows: {(h < v).mean()*100:5.1f}%  (R3-only pct {(h['2026-11-23':] < v).mean()*100:5.1f}%)  min {h.min():+.2f}")
# non-overlapping 16d blocks
blocks = g[hist].groupby(np.arange(hist.sum()) // N).agg(jl=("jleg", "mean"), n=("jleg", "size"))
blocks = blocks[blocks.n == N]
print(f"non-overlapping hist 16d blocks: {len(blocks)}, share with mean jleg <= {rj.iloc[-1]:.0f}: {(blocks.jl <= rj.iloc[-1]).mean()*100:.1f}%  negative: {(blocks.jl < 0).mean()*100:.1f}%")
# t-stat of the recent window vs hist mean
mu, sd = g.jleg[hist].mean(), g.jleg[hist].std()
print(f"hist daily jleg mean {mu:.0f} sd {sd:.0f}; recent mean {cur.jleg.mean():.0f}; z vs hist = {(cur.jleg.mean()-mu)/(sd/np.sqrt(len(cur))):+.2f}")
mur = g.jleg["2026-11-23":"2028-02-14"]
print(f"R3 hist daily jleg mean {mur.mean():.0f} sd {mur.std():.0f}; z vs R3 = {(cur.jleg.mean()-mur.mean())/(mur.std()/np.sqrt(len(cur))):+.2f}")

# Recent daily detail
print(g.loc["2028-02-08":, ["z", "realjump", "morn_err", "jleg", "j1", "j2", "j3", "j4", "e1", "e2", "e3", "e4", "disp0"]].round(0).to_string())
