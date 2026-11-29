"""sf_r7_rk: rank vs PnL policy. Reads the team table (failover api/agent/v1/teams?days=all, saved to
/tmp/sfm_rk_teams_all.json) and the hourly crowd/Ŝ tables of sf_r5_nh. Writes out/*.txt. No API writes.

Usage: .venv/bin/python research/sf_r7_rk/rank_sim.py [teams_json]
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd

R = Path(__file__).resolve().parent
OUT = R / "out"; OUT.mkdir(exist_ok=True)
SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfm_rk_teams_all.json")
rng = np.random.default_rng(7)
log = open(OUT / "rank_sim.txt", "w")
def P(*a):
    s = " ".join(str(x) for x in a); print(s); log.write(s + "\n")

d = json.load(open(SRC))
names = {t["team_id"]: t["team_name"] for t in d["teams"]}
tot = {t["team_name"]: t["overall_pnl_eur"] for t in d["teams"]}
US = d["our_team"]["team_name"]
rows = []
for r in d["daily"]:
    pp = r.get("published_pnl_eur") or {}
    row = {"day": r["day"], "cap": r.get("cap_mw")}
    row.update({names.get(k, k): v for k, v in pp.items()})
    rows.append(row)
D = pd.DataFrame(rows).set_index("day")
teams = [n for n in names.values()]
D[teams] = D[teams].fillna(0.0)          # dashboard convention: omitted = 0
P(f"source {SRC.name} fetched {d['fetched_at_utc']} window {d['window']['start']}..{d['window']['end']} days {len(D)}")
P("caps:", D.cap.value_counts().to_dict())
order = sorted(teams, key=lambda n: -tot[n])
P("\n[0] standings as of", d["window"]["end"])
for i, n in enumerate(order[:10]):
    P(f"  {i+1:2d} {n:28s} {tot[n]/1e6:6.3f}M {'<- us' if n == US else ''}")

D60 = D[D.cap == 60]
WIN = {"all60": D60, "since1030": D60[D60.index >= "2025-10-30"], "sinceH13_0126": D60[D60.index >= "2026-01-26"]}
P("\n[1] 60 MW daily stats: mean k€/d, sd k€/d, corr with us, t(mean - ours)")
for w, X in WIN.items():
    P(f" window {w}: n={len(X)}")
    for n in order[:8] + ([US] if US not in order[:8] else []):
        dd = X[n] - X[US]
        t = dd.mean() / (dd.std() / np.sqrt(len(dd))) if n != US else np.nan
        P(f"  {n:28s} mean {X[n].mean()/1e3:6.2f} sd {X[n].std()/1e3:6.2f} corr {X[n].corr(X[US]):+.2f}  t_vs_us {t:+.2f}")

# ---------- policy deltas from hourly data (proxy q*spread, 60 MW, 07-31..04-25) ----------
h = pd.read_parquet(R.parent / "sf_r5_nh/out/hours.parquet")
s = pd.read_parquet(R.parent / "sf_r5_nh/out/shat_full.parquet")
s["hour"] = pd.to_datetime(s.delivery_utc).dt.hour
h = h.merge(s[["day", "hour", "s_final", "spread"]], on=["day", "hour"], how="inner")
h = h[(h.cap == 60) & h.has_own & h.spread.notna()].copy()
h["q"] = h["ours"]; h["base"] = h.q * h.spread
h["agree"] = h.crowd * np.sign(h.q)              # crowd on our side (realised, not gate-known)
h["absS"] = h.s_final.abs()
P(f"\n[2] hourly policy proxy: {h.day.nunique()} days, {len(h)} hours, base proxy {h.groupby('day').base.sum().mean():+.0f} €/d")
P("  edge €/MWh = sign(q)*spread by crowd-agreement quartile (realised crowd):")
h["aq"] = pd.qcut(h.agree, 4, labels=["Q1 against", "Q2", "Q3", "Q4 with"])
P("  " + h.groupby("aq", observed=True).apply(lambda g: (np.sign(g.q) * g.spread).mean()).round(2).to_string().replace("\n", "\n  "))

pol = {}
def add(name, mask, mode):
    qn = h.q.where(~mask, -h.q if mode == "flip" else 0.0)
    pol[name] = (qn * h.spread).groupby(h.day).sum() - h.groupby("day").base.sum()
    P(f"  {name:34s} hours {mask.mean():.2f}  Δ {pol[name].mean():+7.0f} €/d  t {pol[name].mean()/(pol[name].std()/np.sqrt(len(pol[name]))):+.2f}")
# gate-legal: weakest |Ŝ| hours (the crowd agrees with sign(Ŝ) 75-78 %, so flipping weak-Ŝ hours = taking the less crowded side)
for f in (0.25, 0.50):
    thr = h.absS.quantile(f)
    add(f"flip weakest {int(f*100)}% |S| (<{thr:.1f})", h.absS < thr, "flip")
    add(f"skip weakest {int(f*100)}% |S| (<{thr:.1f})", h.absS < thr, "skip")
# not gate-legal upper bound on decorrelation: realised most crowd-agreeing hours
for f in (0.25, 0.50):
    thr = h.agree.quantile(1 - f)
    add(f"ORACLE flip top {int(f*100)}% crowd-agree", h.agree > thr, "flip")
    add(f"ORACLE skip top {int(f*100)}% crowd-agree", h.agree > thr, "skip")

# ---------- simulation ----------
N60 = int(sys.argv[2]) if len(sys.argv) > 2 else 120     # remaining 60 MW rounds (≈ round 553 at 01:51 → ~693 at 03:00)
N180 = 720
NS = 20000
BLOCK = 5
P(f"\n[3] simulation: remaining {N60} days @60 + {N180} days @180, {NS} paths, stationary block bootstrap (block {BLOCK} d) over joint team-day rows")

def boot_idx(n_src, n_out):
    idx = np.empty((NS, n_out), dtype=np.int32)
    start = rng.integers(0, n_src, (NS, n_out))
    newb = rng.random((NS, n_out)) < 1.0 / BLOCK
    newb[:, 0] = True
    cur = start[:, 0].copy()
    for j in range(n_out):
        cur = np.where(newb[:, j], start[:, j], (cur + 1) % n_src)
        idx[:, j] = cur
    return idx

def simulate(X, us_delta=None, g_lo=1.0, g_hi=1.0, eps=0.0, var_mult=1.0, label=""):
    """X: 60 MW team-day frame. 180 MW day = 3*(g*(1+e_i)*mu_i + (x - mu_i)). g ~ U(g_lo,g_hi) per path (common
    crowd-impact edge haircut), e_i ~ N(0, eps) per team and path (team-specific haircut). us_delta: Series of
    per-day policy Δ (60 MW €), aligned by day where available, else bootstrapped from its own days."""
    cols = order
    A = X[cols].to_numpy(float)
    ui = cols.index(US)
    if us_delta is not None:
        A[:, ui] = A[:, ui] + us_delta.reindex(X.index).to_numpy()   # day-aligned; caller passes a full index
    mu = A.mean(0)
    if var_mult != 1.0:          # (c) more variance, same mean: scale our demeaned daily PnL
        A[:, ui] = mu[ui] + var_mult * (A[:, ui] - mu[ui])
    start = np.array([tot[c] for c in cols])
    i60 = boot_idx(len(A), N60); i180 = boot_idx(len(A), N180)
    S60 = A[i60].sum(1)                                         # (NS, teams)
    dev180 = (A - mu)[i180].sum(1)
    g = rng.uniform(g_lo, g_hi, (NS, 1))
    e = rng.normal(0, eps, (NS, len(cols))) if eps > 0 else 0.0
    S180 = 3 * (N180 * mu * g * (1 + e) + dev180)
    F = start + S60 + S180
    rank = (F > F[:, [ui]]).sum(1) + 1
    return {"P1": (rank == 1).mean(), "P3": (rank <= 3).mean(), "P5": (rank <= 5).mean(), "Erank": rank.mean(),
            "EPnL": (F[:, ui] - start[ui]).mean() / 1e6}

def show(label, r):
    P(f"  {label:58s} P1 {r['P1']:.3f}  P3 {r['P3']:.3f}  P5 {r['P5']:.3f}  E[rank] {r['Erank']:5.2f}  E[rest PnL] {r['EPnL']:+.2f}M")

# (b) EV: proxy q*spread ignores the DA re-clear. Use the proxy's demeaned day shape (the decorrelation) plus the
# re-cleared mean from sf_r6_180 out_dry60 (K 0.02, 253 d): V1 flip|S|<6 -959, V2 flip|S|<13 -2646, V3 cut|S|<13 -392.
# skip 25% is not in r6: assumed -480 (half of V1, as the proxy ratio skip/flip = 0.5).
RECLEAR = {"flip weakest 25%": -959, "skip weakest 25%": -480, "flip weakest 50%": -2646, "skip weakest 50%": -392}
XP = D60[D60.index.isin(pol[list(pol)[0]].index)]          # paired window: 60 MW days with hourly coverage
P(f"\n paired window for policy sims: {XP.index.min()}..{XP.index.max()} n={len(XP)}")
P("  corr of our daily PnL with top-5 (mean) under each policy (EV-adjusted shape):")
top5 = [n for n in order if n != US][:5]
pdl = {}
for k, ev in RECLEAR.items():
    key = [p for p in pol if p.startswith(k)][0]
    dl = pol[key].reindex(XP.index).fillna(0.0)
    pdl[k] = dl - dl.mean() + ev
    u = XP[US] + pdl[k]
    P(f"   {k:20s} EV {ev:+5d} €/d  corr " + " ".join(f"{XP[n].corr(u):+.2f}" for n in top5) + f"  (current " + " ".join(f"{XP[n].corr(XP[US]):+.2f}" for n in top5) + ")")
SC = {"g=1 (linear 3x)": (1, 1, 0), "g~U(0.3,1), team e sd 0.3": (0.3, 1.0, 0.3), "g~U(-0.3,0.7), e sd 0.5 (crowd tax)": (-0.3, 0.7, 0.5)}
for w, X in (("paired 07-31..04-25", XP), ("all60", D60), ("sinceH13_0126", WIN["sinceH13_0126"])):
    P(f"\n window {w} (n={len(X)})")
    for sc, (lo, hi, ep) in SC.items():
        P(f" scenario {sc}")
        show("(a) current book", simulate(X, None, lo, hi, ep))
        if w.startswith("paired"):
            for k, ev in RECLEAR.items():
                show(f"(b) {k} |S|, re-clear EV {ev:+d}", simulate(X, pdl[k], lo, hi, ep))
                show(f"(b0) {k} |S|, EV 0 (decorrelation only)", simulate(X, pdl[k] - ev, lo, hi, ep))
        for vm in (1.5, 2.0):
            show(f"(c) var x{vm} same EV", simulate(X, None, lo, hi, ep, var_mult=vm))
        for dm in (-1000, 1000, 2000):
            show(f"(ref) {dm:+d} €/d EV @60 (×3 @180)", simulate(X, pd.Series(float(dm), index=X.index), lo, hi, ep))
log.close()
