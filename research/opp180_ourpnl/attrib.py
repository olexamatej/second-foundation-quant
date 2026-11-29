"""Attribute our realised r3 PnL (VM analysis team.pnl = q*y) by hour, component, regime; compare with leaders."""
import re, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import load

A, B = sys.argv[1] if len(sys.argv) > 1 else "2027-05-01", sys.argv[2] if len(sys.argv) > 2 else "2027-06-30"
d = load.hourly()
d = d[d.settled].copy()

# --- gate-legal components the live book added (bot/strategy.py) ---
def hour_shape(day):  # mean(spread - day mean) per hour over D-15..D-2 (14 days), full days only
    x = d[(d.day >= day - pd.Timedelta(days=15)) & (d.day < day - pd.Timedelta(days=1))]
    x = x[x.groupby("day").y.transform("size") >= 20]
    if x.day.nunique() < 7: return {}
    rel = x.y - x.groupby("day").y.transform("mean")
    return rel.groupby(x.h).mean().to_dict()

wmean = d.set_index(["day", "h"])[["w1", "w2", "w3", "w4"]].mean(axis=1)
def jump_z(day):
    try: return (wmean[(day, 0)] - wmean[(day - pd.Timedelta(days=1), 23)] - 300) / 2300
    except KeyError: return np.nan

def knobs(s):
    s = s if isinstance(s, str) else ""
    j = re.search(r"-jump(\d+)", s); nj = re.search(r"-njump(\d+)", s)
    return (float(j.group(1)) if j else 0.0, float(nj.group(1)) if nj else 0.0, "shape14x2" in s, s.startswith("rhat"))

days = sorted(d.day.unique())
sh = {day: hour_shape(day) for day in days}
zz = {day: jump_z(day) for day in days}
d["z"] = d.day.map(zz)
d["shp"] = [sh[a].get(h, 0.0) for a, h in zip(d.day, d.h)]
kn = d.strategy.map(knobs)
d["J"], d["NJ"], d["SH"], d["RH"] = [kn.map(lambda k: k[i]) for i in range(4)]
d["night"] = d.h < 6
w = np.where(d.h < 12, 1.0, np.where(d.h < 18, 0.5, 0.0))
d["i_shape"] = np.where(d.night | ~d.SH, 0.0, 2.0 * d.shp)
d["i_jump"] = np.where(d.night, d.NJ * d.z, d.J * d.z * w).astype(float)
d["i_jump"] = d.i_jump.fillna(0.0)
d["yq"] = d.q * d.y

W = d[(d.day >= A) & (d.day <= B) & d.pnl.notna()].copy()
ndays = W.day.nunique()
out = []
P = lambda *a: out.append(" ".join(str(x) for x in a))
P(f"window {A}..{B}: {ndays} days, settled to {d.t.max()}, realised {W.pnl.sum()/ndays:,.0f} EUR/day")

def tstat(s):
    s = s.dropna(); return s.mean() / (s.std(ddof=1) / np.sqrt(len(s))) if len(s) > 2 and s.std() > 0 else np.nan

# --- by hour ---
H = W.groupby("h").agg(pnl=("pnl", "sum"), q=("q", "mean"), aq=("q", lambda x: x.abs().mean()), y=("y", "mean"))
H["pnl_d"] = H.pnl / ndays
P("\nBY HOUR (EUR/day, mean q MW, mean |q|, mean spread)")
P(H[["pnl_d", "q", "aq", "y"]].round(1).to_string())

# --- fill fractions: regress realised q on the intended MW of each component ---
V = W[~W.RH]  # rhat-mm days have a different book
n_ = V[V.night & (V.i_jump.abs() > 0)]
f_n = (n_.q * n_.i_jump).sum() / (n_.i_jump ** 2).sum()
dv = V[~V.night].copy()
for c in ["q", "i_shape", "i_jump"]:
    dv[c + "_dm"] = dv[c] - dv.groupby("day")[c].transform("mean")
X = dv[["i_shape_dm", "i_jump_dm"]].to_numpy(); yv = dv.q_dm.to_numpy()
bs, bj = np.linalg.lstsq(X, yv, rcond=None)[0]
# day-level: does the day-mean of q track the day-mean of the jump?
dm = dv.groupby("day")[["q", "i_jump", "i_shape"]].mean()
bj_day = np.polyfit(dm.i_jump, dm.q, 1)[0] if dm.i_jump.std() > 0 else np.nan
P(f"\nFILL: night q/intended jump = {f_n:.2f} (n {len(n_)}); day within-day slope shape {bs:.2f}, jump {bj:.2f}; "
  f"day-mean slope jump {bj_day:.2f}; mean |q| day {dv.q.abs().mean():.1f} MW vs intended |shape+jump| "
  f"{(dv.i_shape + dv.i_jump).abs().mean():.1f}")

# --- component attribution (day hours: fitted fills; night: all of q is the jump book) ---
W["c_night"] = np.where(W.night, W.q, 0.0)
fs, fj = np.clip(bs, 0, 1.5), np.clip(bj, 0, 1.5)
W["c_shape"] = np.where(W.night, 0.0, fs * W.i_shape)
W["c_jump"] = np.where(W.night, 0.0, fj * W.i_jump)
res = np.where(W.night, 0.0, W.q - W.c_shape - W.c_jump)
W["res"] = res
dmean = W[~W.night].groupby("day").res.mean()
W["c_sday"] = np.where(W.night, 0.0, W.day.map(dmean))
W["c_sintra"] = W.res - W.c_sday
W.loc[W.RH, ["c_shape", "c_jump", "c_sday", "c_sintra", "c_night"]] = 0.0
W["c_rhat"] = np.where(W.RH, W.q, 0.0)
comps = ["c_sday", "c_sintra", "c_shape", "c_jump", "c_night", "c_rhat"]
C = pd.DataFrame({c: (W[c] * W.y).groupby(W.day).sum() for c in comps})
C["total"] = W.groupby("day").pnl.sum()
P("\nCOMPONENTS (EUR/day, t over days; q-weighted share of realised q*y)")
for c in comps + ["total"]:
    P(f"  {c:9s} {C[c].mean():9,.0f}  t {tstat(C[c]):5.2f}  mean|MW| {W[c].abs().mean() if c in W else W.q.abs().mean():5.1f}")
# intended-book check (no fill scaling): what each tilt would have earned at full size
I = pd.DataFrame({"shape_full": (W.i_shape * W.y).groupby(W.day).sum(), "jump_full": (np.where(W.night, 0, W.i_jump) * W.y).groupby(W.day).sum(),
                  "njump_full": (np.where(W.night, W.i_jump, 0) * W.y).groupby(W.day).sum()})
for c in I: P(f"  intended {c:10s} {I[c].mean():9,.0f}  t {tstat(I[c]):5.2f}")

# --- regimes ---
K = load.krejzac_days(A, B)
reg = pd.Series({pd.Timestamp(k): v["regime"] for k, v in K.items() if v.get("complete")})
dd = W.groupby("day").agg(werr=("wind_err", lambda x: x.abs().mean()), serr=("solar_err", lambda x: x.abs().mean()),
                          y=("y", "mean"), ay=("y", lambda x: x.abs().mean()),
                          wdom=("driver", lambda x: (x == "wind").mean()), sdom=("driver", lambda x: (x == "solar").mean()))
dd["regime"] = reg
dd["drv"] = np.where(dd.wdom >= 0.5, "wind", np.where(dd.sdom >= 0.3, "solar", "other"))
dd["trend"] = np.where(dd.regime.str.startswith("one_sided"), "one_sided", "mixed")
dd["absz"] = pd.Series(zz).reindex(dd.index).abs()
dd["jumpday"] = np.where(dd.absz >= 0.5, "big_jump", "small_jump")
C = C.join(dd)

# --- leaders on the same days ---
teams = {}
for k, v in K.items():
    for t in v["teams"]:
        teams.setdefault(t["team_name"], {})[pd.Timestamp(k)] = (t["pnl_eur"], t.get("implied_avg_mw"))
T = pd.DataFrame({n: {k: x[0] for k, x in m.items()} for n, m in teams.items()})
M = pd.DataFrame({n: {k: x[1] for k, x in m.items()} for n, m in teams.items()})
els = [c for c in T if c.startswith("Els")][0]
C["els"], C["meow"], C["us_k"] = T[els], T["Meow"], T["bahnaci.cz"]
C["mw_els"], C["mw_meow"], C["mw_us"] = M[els], M["Meow"], M["bahnaci.cz"]
C["gap_els"], C["gap_meow"] = C.total - C.els, C.total - C.meow
P(f"\nkrejzac vs VM our pnl check: mean |diff| {(C.us_k - C.total).abs().mean():.1f} EUR/day")
P("\nBY DAY TYPE (EUR/day): us, Els, Meow, gap vs Els, gap vs Meow, n; our components")
for key in ["regime", "drv", "trend", "jumpday"]:
    g = C.groupby(key).agg(n=("total", "size"), us=("total", "mean"), els=("els", "mean"), meow=("meow", "mean"),
                           gap_els=("gap_els", "mean"), gap_meow=("gap_meow", "mean"),
                           sday=("c_sday", "mean"), sintra=("c_sintra", "mean"), shape=("c_shape", "mean"),
                           jump=("c_jump", "mean"), night=("c_night", "mean"),
                           mw_us=("mw_us", "mean"), mw_els=("mw_els", "mean"), mw_meow=("mw_meow", "mean"))
    g["gap_els_share"] = g.gap_els * g.n / ndays
    P(f"-- {key}"); P(g.round(0).to_string())

# direction on one-sided days: sign agreement of implied MW with mean spread
os_ = C[C.trend == "one_sided"]
for n in ["us", "els", "meow"]:
    P(f"one-sided days: {n} implied MW signed toward the day ({len(os_)} d): "
      f"{(np.sign(os_.y) * os_['mw_' + n]).mean():.1f} MW, right side {(np.sign(os_.y) == np.sign(os_['mw_' + n])).mean():.0%}")
# our day-mean q vs day mean spread
dq = W[~W.night].groupby("day").q.mean()
P(f"corr(our day-mean q 06-23, day-mean spread) {np.corrcoef(dq, dd.y.reindex(dq.index))[0,1]:+.2f}; "
  f"corr(Els implied MW, day spread) {C[['mw_els','y']].corr().iloc[0,1]:+.2f}; Meow {C[['mw_meow','y']].corr().iloc[0,1]:+.2f}")
P("\nWORST 8 DAYS vs Els")
P(C.sort_values("gap_els")[["total", "els", "meow", "regime", "drv", "absz", "c_sday", "c_sintra", "c_shape", "c_jump", "c_night", "mw_us", "mw_els"]].head(8).round(1).to_string())
txt = "\n".join(out); print(txt)
(Path(__file__).resolve().parent / f"out_{A}_{B}.txt").write_text(txt + "\n")
C.to_csv(Path(__file__).resolve().parent / f"days_{A}_{B}.csv")
W.to_parquet(Path(__file__).resolve().parent / "cache" / f"hours_{A}_{B}.parquet")
