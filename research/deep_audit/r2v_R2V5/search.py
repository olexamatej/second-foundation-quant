"""R2V5: open search for an R2 rule (2025-07-31..2026-04-25), re-cleared vs live H13 on the live curves.

Engine: research/sf_r5_nh/out/hours_base.pkl (base curve with our orders stripped, anchor d, realised, net_act per
hour 06-23 UTC). Every variant only changes the Ŝ fed to the H13 ladder (bot.strategy_v2rs.ladder) at the given cap.
Gate = D-1 12:00 UTC. Gate-legal inputs: Ŝ components (shat_full), spread D-1 00..11 (ry12), decoded crowd net of
D-1 (the D-1 curve is released while round D is open, sf_r5_nh/latency_probe.py), outlook forecasts for D and D-1,
krejzac team day results up to D-2 only (D-1 settles after the gate).
Walk-forward fits: expanding window from 2025-07-31, refit on the 1st of each month, fit only on days < month start.
August 2025 is warm-up: fitted variants trade the baseline there (Δ = 0).
Run: .venv/bin/python -I research/deep_audit/r2v_R2V5/search.py [cap]
"""
import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

NH = ROOT / "research/sf_r5_nh/out"
TMP = Path("/tmp/r2v_R2V5"); TMP.mkdir(exist_ok=True)
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.0195, 0.028)
CAP = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0

recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")
day = H.index.floor("D")

# ---------------- features
sh = pd.read_parquet(NH / "shat_full.parquet").set_index("delivery_utc")
for c in ["s_v2", "s_v2r", "drift", "thermal", "s_final", "spread"]:
    H[c] = sh[c].reindex(H.index).to_numpy()
sp = sh.spread.dropna()
m12 = sp[sp.index.hour < 12]
y12 = m12.groupby(m12.index.floor("D")).mean()
H["ry12"] = (day - pd.Timedelta(days=1)).map(y12).to_numpy()
# same-hour spread D-1 is NOT legal for hours >= 12; use D-2 same hour (persistence)
H["sp_l2"] = sp.reindex(H.index - pd.Timedelta(days=2)).to_numpy()
cr = pd.read_parquet(NH / "hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
for col in ["net", "crowd"]:
    H[f"{col}_l1"] = cr[col].reindex(H.index - pd.Timedelta(days=1)).to_numpy()
    dm = cr[col].groupby(cr.index.floor("D")).mean()
    H[f"{col}_dm1"] = (day - pd.Timedelta(days=1)).map(dm).to_numpy()


# outlook forecasts -> residual load forecast (median across forecasters), D vs D-1 same hour
def outlook():
    O = {}
    for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
        for o in json.load(open(f)).get("outlook", []):
            O[o["delivery_start"]] = o
    x = pd.DataFrame(list(O.values()))
    x.index = pd.to_datetime(x.delivery_start, utc=True)
    med = lambda p: x[[c for c in x if c.startswith(p)]].median(axis=1)  # noqa: E731
    return (med("load_forecaster") - med("wind_forecaster") - med("solar_forecaster")).sort_index()


rl = outlook()
H["rl"] = rl.reindex(H.index).to_numpy() / 1e3
H["drl"] = H.rl - rl.reindex(H.index - pd.Timedelta(days=1)).to_numpy() / 1e3
# day-mean residual-load change (smoother)
H["drl_dm"] = H.groupby("day").drl.transform("mean")

# krejzac: leaders = top-5 by cumulative PnL through D-2 (walk-forward), their mean signed position share on D-2
K = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    j = json.load(open(f))
    for t in j["teams"]:
        K.append(dict(day=j["day"], team=t["team_name"], pnl=t["pnl_eur"], mw=t.get("implied_avg_mw"), cap=j.get("cap_mw"),
                      us=t.get("is_us", False)))
K = pd.DataFrame(K)
K["day"] = pd.to_datetime(K.day)
P = K.pivot(index="day", columns="team", values="pnl").sort_index()
M = K.pivot(index="day", columns="team", values="mw").sort_index()
cum = P.cumsum()
lead_pos, crowd_pos = {}, {}
for d in P.index:
    prev = d - pd.Timedelta(days=1)  # leaders defined by cum PnL through d (used on d+2)
    top = cum.loc[d].drop(K[K.us].team.iloc[0], errors="ignore").nlargest(5).index
    lead_pos[d] = M.loc[d, top].mean()
    crowd_pos[d] = M.loc[d].mean()
lead_pos, crowd_pos = pd.Series(lead_pos), pd.Series(crowd_pos)
H["lead_d2"] = (day.tz_localize(None) - pd.Timedelta(days=2)).map(lead_pos).to_numpy()
H["kcrowd_d2"] = (day.tz_localize(None) - pd.Timedelta(days=2)).map(crowd_pos).to_numpy()

H.to_parquet(TMP / f"feat.parquet")
print(f"coverage {len(H)} h, {H.day.nunique()} d, {H.day.min()}..{H.day.max()} | cap {CAP:g}")
print("NaN share:", H[["ry12", "sp_l2", "net_l1", "drl", "lead_d2"]].isna().mean().round(3).to_dict())


# ---------------- engine
def run(s_vec):
    rs.WEAK_S = 13.0
    out = np.zeros((len(recs), len(KS)))
    for j, (r, s) in enumerate(zip(recs, s_vec)):
        if not np.isfinite(s) or s == 0:
            continue
        bk = rs.ladder(float(s), r["d"], CAP, 10, LO, HI)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        for i, k in enumerate(KS):
            out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    return pd.DataFrame(out, index=H.index, columns=[f"K{k}" for k in KS])


def hac_t(x, L=None):
    x = np.asarray(x, float); n = len(x)
    L = L or int(np.floor(4 * (n / 100) ** (2 / 9)))
    e = x - x.mean(); g0 = e @ e / n
    v = g0 + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l] / n) for l in range(1, L + 1))
    return x.mean() / np.sqrt(v / n) if v > 0 else np.nan


BLOCKS = [("Aug-Oct", "2025-07-31", "2025-11-01"), ("Nov-Jan", "2025-11-01", "2026-02-01"), ("Feb-Apr", "2026-02-01", "2026-05-01")]


def stats(dh, col="K0.0195", skip_warm=False):
    d = dh[col].groupby(dh.index.floor("D")).sum()
    if skip_warm:
        d = d[d.index >= "2025-09-01"]
    o = dict(n=len(d), mean=d.mean(), t=hac_t(d), tot=d.sum(), ex5=d.drop(d.nlargest(5).index).sum(), pos=(d > 0).mean())
    for nm, a, b in BLOCKS:
        x = d[(d.index >= a) & (d.index < b)]
        o[nm] = x.mean(); o[nm + "_t"] = hac_t(x) if len(x) > 5 else np.nan
    return o


# ---------------- walk-forward linear predictor
def wf_fit(cols, y="spread", ridge=0.0, intercept=True):
    """Fitted Ŝ' = X·b, b refit monthly on days < month start (expanding). Warm-up month -> NaN (= baseline)."""
    out = np.full(len(H), np.nan)
    months = pd.date_range("2025-09-01", "2026-05-01", freq="MS", tz="UTC")
    for a, b in zip(months[:-1], months[1:]):
        tr = H[(H.index < a)].dropna(subset=cols + [y])
        te = ((H.index >= a) & (H.index < b))
        g = H[te]
        X = np.column_stack(([np.ones(len(tr))] if intercept else []) + [tr[c].to_numpy(float) for c in cols])
        R = ridge * np.eye(X.shape[1])
        if intercept:
            R[0, 0] = 0
        coef = np.linalg.solve(X.T @ X + R, X.T @ tr[y].to_numpy())
        Xg = np.column_stack(([np.ones(len(g))] if intercept else []) + [g[c].fillna(0).to_numpy(float) for c in cols])
        out[te] = Xg @ coef
        if a.month in (9, 1, 4):
            print(f"    fit {cols} @{a.date()}: {np.round(coef, 3)}")
    return out


s = H.s_final.to_numpy()
assert np.allclose(np.nan_to_num(s), np.nan_to_num(H.s.to_numpy()), atol=1e-6), "s_final != traded s"


def keep(v):  # warm-up / missing -> baseline Ŝ
    v = np.asarray(v, float)
    return np.where(np.isfinite(v) & (v != 0), v, s)


V = {}
# (a) copy leaders / D-1 morning sign
V["a1 sign(ry12)·|Ŝ|"] = keep(np.sign(H.ry12) * np.abs(s))
V["a2 Ŝ := ry12 (raw)"] = keep(H.ry12.to_numpy())
V["a3 WF spread~Ŝ+ry12"] = keep(wf_fit(["s_final", "ry12"]))
V["a4 sign(lead_d2)·|Ŝ|"] = keep(np.sign(H.lead_d2) * np.abs(s))
V["a5 WF spread~Ŝ+lead_d2"] = keep(wf_fit(["s_final", "lead_d2"]))
V["a6 agree-gate: Ŝ if sign(Ŝ)=sign(ry12) else Ŝ/2"] = np.where(np.sign(s) == np.sign(H.ry12), s, s / 2)
# (b) crowd lag-1 (decoded curve, gate-legal) and krejzac crowd D-2
V["b1 WF spread~Ŝ+net_l1+net_dm1"] = keep(wf_fit(["s_final", "net_l1", "net_dm1"]))
V["b2 WF spread~Ŝ+crowd_dm1"] = keep(wf_fit(["s_final", "crowd_dm1"]))
V["b3 fade: Ŝ/2 if crowd_dm1 agrees w/ Ŝ"] = np.where(np.sign(H.crowd_dm1) == np.sign(s), s / 2, s)
V["b4 WF spread~Ŝ+kcrowd_d2"] = keep(wf_fit(["s_final", "kcrowd_d2"]))
# (c) refit Ŝ component weights on R2
V["c1 WF spread~s_v2r+drift+thermal"] = keep(wf_fit(["s_v2r", "drift", "thermal"]))
V["c2 WF spread~s_v2+s_v2r+drift+thermal"] = keep(wf_fit(["s_v2", "s_v2r", "drift", "thermal"]))
V["c3 WF c1 no intercept"] = keep(wf_fit(["s_v2r", "drift", "thermal"], intercept=False))
# (d) fundamentals sign rules
V["d1 WF spread~Ŝ+drl"] = keep(wf_fit(["s_final", "drl"]))
V["d2 WF spread~drl (alone)"] = keep(wf_fit(["drl"]))
V["d3 WF spread~Ŝ+drl_dm+ry12"] = keep(wf_fit(["s_final", "drl_dm", "ry12"]))
# kitchen sink
V["e1 WF all (Ŝ comps+ry12+net_l1+drl+lead)"] = keep(wf_fit(["s_v2r", "drift", "thermal", "ry12", "net_dm1", "drl", "lead_d2"], ridge=10.0))

base = run(s)
b = base.groupby(base.index.floor("D")).sum()
print(f"baseline H13 re-cleared @{CAP:g}: " + " | ".join(f"{c} {b[c].mean():+.0f}/d" for c in b))
rows = []
for name, v in V.items():
    dh = run(v) - base
    flips = (np.sign(v) != np.sign(s)).mean()
    st = {k: stats(dh, col=f"K{k}") for k in KS}
    m = st[0.0195]
    signs = sum(np.sign(m[nm]) == np.sign(m["mean"]) for nm, *_ in BLOCKS)
    rows.append(dict(var=name, flips=flips, mean=m["mean"], t=m["t"], tot=m["tot"], ex5=m["ex5"], pos=m["pos"],
                     **{nm: m[nm] for nm, *_ in BLOCKS}, **{nm + "_t": m[nm + "_t"] for nm, *_ in BLOCKS},
                     blocks_same=signs, t_K0087=st[0.0087]["t"], t_K028=st[0.028]["t"], m_K0087=st[0.0087]["mean"], m_K028=st[0.028]["mean"]))
    print(f"{name:46s} fl {flips:.2f} | {m['mean']:+6.0f}/d t {m['t']:+5.2f} tot {m['tot']/1e3:+6.0f}k ex5 {m['ex5']/1e3:+6.0f}k "
          f"pos {m['pos']:.2f} | " + " ".join(f"{nm} {m[nm]:+6.0f}" for nm, *_ in BLOCKS) + f" | K.0087 t {st[0.0087]['t']:+.2f} K.028 t {st[0.028]['t']:+.2f}", flush=True)
R = pd.DataFrame(rows)
R.to_csv(Path(__file__).resolve().parent / f"results_cap{int(CAP)}.csv", index=False)
print(f"variants: {len(V)}")
