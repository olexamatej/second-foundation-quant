"""Proxy-test copying leader behaviours as gate-legal tilts.
Tilt q_h (MW, + = buy) is added to our logged hourly net p_h; linear proxy with own impact K:
  dPnL_h = q_h*s_h - K*q_h*(p_h+q_h),  |p_h+q_h| <= cap (q clipped).
r3/r2/r1: our net from runs/live/pnl.jsonl (last revision per day), spread from krejzac hours.
history 2023-24: tilt-only (p=0), spread from archive prices_hourly. Lags: only days <= D-2 used (gate D-1 12:00)."""
import json, glob, numpy as np, pandas as pd, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
D = ROOT / "data/lead180_luck"
K = 0.0195; W = 0.10  # tilt = 10% of cap
h = pd.read_csv(D / "hours.csv")
t = pd.read_csv(D / "team_day.csv")
P = t.pivot_table(index="day", columns="team", values="pnl")

# our net per day-hour from the live log (last revision per day)
last = {}
for line in open(ROOT / "runs/live/pnl.jsonl"):
    r = json.loads(line); last[r["day"]] = r
net = {}
for day, r in last.items():
    for x in r["hours"]:
        k = (day, int(x["hour"])); net[k] = net.get(k, 0.0) + (1 if x["side"] == "buy" else -1) * (x.get("filled") or 0.0)
h["p"] = [net.get((d, hr), 0.0) for d, hr in zip(h.day, h.hour)]
h["have_log"] = h.day.isin(last.keys())

# history 2023-24
H = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
hist = pd.concat([pd.read_parquet(f, columns=["delivery_utc", "spread_eur_mwh"]) for f in H])
hist["day"] = hist.delivery_utc.dt.strftime("%Y-%m-%d"); hist["hour"] = hist.delivery_utc.dt.hour
hist = hist.rename(columns={"spread_eur_mwh": "spread"}).dropna(subset=["spread"])
hist = hist[hist.day < "2025-01-01"].assign(cap=180.0, p=0.0, have_log=True)
A = pd.concat([hist[["day", "hour", "spread", "cap", "p", "have_log"]], h[["day", "hour", "spread", "cap", "p", "have_log"]]], ignore_index=True)
A = A.sort_values(["day", "hour"]).reset_index(drop=True)
A["era"] = np.where(A.day < "2025-01-01", "hist", A.cap.map({20.0: "r1_20", 60.0: "r2_60", 180.0: "r3_180"}))
day = A.groupby("day").agg(ms=("spread", "mean"), era=("era", "first"), cap=("cap", "first"))
day["fb"] = day.ms * 24 * day.cap

# ---- day-level gate-legal signals (value for day D uses days <= D-2) ----
sig = pd.DataFrame(index=day.index)
sig["MOM5"] = np.sign(day.ms.shift(2).rolling(5).mean())          # Mixstars-style trend follow
sig["MOM20"] = np.sign(day.ms.shift(2).rolling(20).mean())        # month-level regime follow
sig["SHORT"] = -1.0                                               # r3 leaders' persistent below-field long bias
# leader-direction copy: trailing 10d beta-to-FB of the top-4 teams by trailing 30d PnL (both lag 2), live only
fbv = day.fb.reindex(P.index); cand = []
for i, d in enumerate(P.index):
    if i < 32: cand.append(np.nan); continue
    w30 = P.index[i - 31:i - 1]; w10 = P.index[i - 11:i - 1]
    top = P.loc[w30].sum().nlargest(4).index
    x = fbv.loc[w10].values
    b = [np.polyfit(x, P.loc[w10, tm].values, 1)[0] for tm in top]
    cand.append(np.sign(np.mean(b)))
sig["LEADB"] = pd.Series(cand, index=P.index)
# field-fade: minus sign of trailing 10d median beta (crowd-fade at 180 MW)
fb_ = []
for i, d in enumerate(P.index):
    if i < 12: fb_.append(np.nan); continue
    w10 = P.index[i - 11:i - 1]; x = fbv.loc[w10].values
    fb_.append(-np.sign(np.median([np.polyfit(x, P.loc[w10, tm].values, 1)[0] for tm in P.columns])))
sig["FADE"] = pd.Series(fb_, index=P.index)
# hour-shape copy: short 20-23 UTC (leaders + field late-short, persistent block)
HOURRULE = {"LATE_SHORT": (range(20, 24), -1.0)}

def evaluate(name):
    a = A.copy()
    if name in HOURRULE:
        hrs, sgn = HOURRULE[name]; a["s"] = np.where(a.hour.isin(hrs), sgn, 0.0)
    else:
        a["s"] = a.day.map(sig[name])
    a = a[a.s.notna() & a.have_log]
    q = a.s * W * a.cap
    q = np.clip(a.p + q, -a.cap, a.cap) - a.p
    a["d"] = q * a.spread - K * q * (a.p + q)
    g = a.groupby("day").agg(d=("d", "sum"), era=("era", "first"))
    g = g[g.index.isin(a.day)]
    return g

def summ(g):
    if len(g) < 5: return dict(n=len(g))
    x = g.d.values; srt = np.sort(x)[::-1]
    return dict(n=len(x), eur_d=x.mean(), t=x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), ex5=srt[5:].sum() / 1e3, tot_k=x.sum() / 1e3)

rows = []
for name in ["MOM5", "MOM20", "SHORT", "LEADB", "FADE", "LATE_SHORT"]:
    g = evaluate(name)
    for era in ["hist", "r1_20", "r2_60", "r3_180"]:
        s = summ(g[g.era == era]); rows.append(dict(cand=name, era=era, **s))
    r3 = g[g.era == "r3_180"]
    for mo, gg in r3.groupby(r3.index.str[:7]):
        rows.append(dict(cand=name, era="r3 " + mo, **summ(gg)) if len(gg) >= 5 else dict(cand=name, era="r3 " + mo, n=len(gg), tot_k=gg.d.sum() / 1e3))
R = pd.DataFrame(rows)
pd.set_option("display.width", 200, "display.precision", 2, "display.max_rows", 200)
print(f"tilt W={W} of cap, K={K}; r3 proxy uses logged hourly book (impact caveat: K is own-impact only)")
print(R.to_string(index=False))
# Tier check
print("\nTier check (hist = 2023-24 archive for day/hour rules; LEADB/FADE have no history -> r2 used as 'hist'):")
for name in R.cand.unique():
    x = R[R.cand == name].set_index("era")
    hk = "hist" if not np.isnan(x.loc["hist", "t"]) else "r2_60"
    th, tl = x.loc[hk, "t"], x.loc["r3_180", "t"]
    z = (th + tl) / np.sqrt(2)
    tierA = th >= 2 and tl >= 0 and x.loc["r3_180", "ex5"] > 0
    tierB = np.sign(th) == np.sign(tl) and z >= 2
    print(f"{name:11s} hist({hk}) t {th:+.2f}  r2 t {x.loc['r2_60','t']:+.2f}  r3 t {tl:+.2f} ({x.loc['r3_180','eur_d']:+.0f} EUR/d, ex5 {x.loc['r3_180','ex5']:+.0f}k)  z {z:+.2f}  -> {'PASS_A' if tierA else ('PASS_B' if tierB else 'KILL')}")
R.to_csv(D / "copy_results.csv", index=False)
