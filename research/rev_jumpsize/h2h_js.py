"""rev_jumpsize: walk-forward jump-size multipliers and hour-coverage variants vs live 2a9c2b4 (audit NEW).
Frame / own-book / re-clear machinery copied from research/audit_2a9c2b4/h2h.py (same inputs), harness base rebuilt
to 2027-09-22 with the audit's prep.py into /tmp/rev_jumpsize/h/base.parquet. Curves to 2027-09-21.
  .venv/bin/python -I research/rev_jumpsize/h2h_js.py   -> /tmp/rev_jumpsize/h2h.parquet
"""
import importlib.util, itertools, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
OUT = Path("/tmp/rev_jumpsize"); OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = OUT / "new_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("uni_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT
rmm.M_START, rmm.M_END = 8.0, 44.0
from bot.features import DA_WEIGHTS, PROVIDERS

# ---- frame (identical to audit h2h.py)
df = rc.frame()
c = pd.read_csv("/tmp/sf_r3x/data/r3.csv")
c["delivery_utc"] = pd.to_datetime(c.delivery_utc, utc=True)
c = c[~c.delivery_utc.isin(df.delivery_utc)].dropna(subset=["market.spread_eur_mwh"]).copy()
if len(c):
    add = pd.DataFrame({"delivery_utc": list(c.delivery_utc)})
    for g in ("wind", "solar", "load"):
        Fm = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in c[f"forecasts.{g}.forecasters_mw"]], float).reshape(-1, 4)
        for i, pr in enumerate(PROVIDERS):
            add[f"{g}_{pr}"] = Fm[:, i]
    add["thermal_announced_mw"] = c["forecasts.thermal.announced_mw"].values
    add["da"] = c["market.day_ahead_price_eur_mwh"].values; add["rt"] = c["market.realised_price_eur_mwh"].values
    for col in ("wind_installed_mw", "solar_installed_mw"):
        add[col] = np.nan
    df = pd.concat([df, add], ignore_index=True).sort_values("delivery_utc").reset_index(drop=True)
    for col in ("wind_installed_mw", "solar_installed_mw"):
        df[col] = df[col].ffill()
    df["spread"] = df.rt - df.da; df["day"] = df.delivery_utc.dt.strftime("%Y-%m-%d"); df["hour"] = df.delivery_utc.dt.hour
for tech in ("solar", "wind", "load"):
    df[f"{tech}_da"] = np.column_stack([df[f"{tech}_{p}"].to_numpy(float) for p in PROVIDERS]) @ DA_WEIGHTS[tech]
print("frame", df.delivery_utc.min(), df.delivery_utc.max(), flush=True)


def ew_bias(df, tgt_col, pred_col, days=21, prior=2.0, hl=5.0):
    t = df.delivery_utc.dt.tz_convert(None).to_numpy()
    tgt, pred, hr = df[tgt_col].to_numpy(float), df[pred_col].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        gate = (pd.Timestamp(d) - pd.Timedelta(hours=12)).to_datetime64()
        m = (t + np.timedelta64(1, "h") <= gate) & (t >= gate - np.timedelta64(days, "D"))
        m &= np.isfinite(tgt) & np.isfinite(pred)
        if m.sum() < 72:
            continue
        res = tgt[m] - pred[m]; age = (gate - t[m]) / np.timedelta64(1, "D"); w = 0.5 ** (np.maximum(age, 0) / hl)
        gm = (w * res).sum() / w.sum()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            b = ((w[mh] * res[mh]).sum() + prior * gm) / (w[mh].sum() + prior) if mh.sum() >= 3 else gm
            out[i] = np.clip(b, -100, 100)
    return out


vm = rc.core.fitted(int(rc.core.training_arrays()["t"].max()) + 1, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat_ew"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

books, nets = {}, {}
for line in itertools.chain(open(ROOT / "data/rev_jumpsize/pnl_local_0510.jsonl"), open(ROOT / "data/rev_jumpsize/pnl_vm_0441.jsonl")):
    try:
        r = json.loads(line)
    except Exception:
        continue
    if r.get("voided_by"):
        continue
    b, n = {}, {}
    for x in r.get("hours") or []:
        h = int(x["hour"])
        b.setdefault(h, []).append((x["side"], float(x["price"]), float(x["mw"])))
        n[h] = n.get(h, 0.0) + (1 if x["side"] == "buy" else -1) * float(x.get("filled") or 0.0)
    books[r["day"]], nets[r["day"]] = b, n

B = pd.read_parquet(OUT / "h/base.parquet").set_index("t")
cf = rc.curves()
L2 = F["load_forecaster_2"]
def jlz_of(day):
    a = L2.get(pd.Timestamp(day + " 00:00", tz="UTC")); b = L2.get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    if a is None or b is None or not np.isfinite(a) or not np.isfinite(b):
        return 0.0
    return float(np.clip((a - b) / 1200.0, -4, 4))

# ---- variant = (mN, mE, mL, mD, night_end_h, eve_start_h, ext_scale)
BASE = (1.0, 1.0, 1.0, 1.0, 6, 18, 1.0)
def book(v, rn, b, h, cap, jlz):
    mN, mE, mL, mD, ne_h, ev_h, xs = v
    jz = b.jz
    if h < 6:
        q0 = 40.0 * mD * jz
    else:
        S = b.S if np.isfinite(b.S) else 0.0
        q0 = 0.025 * S / 0.039 + 2.0 * b.sh + 80.0 * mD * jz * b.jw
    q0 = float(np.clip(q0, -cap, cap))
    if h < ne_h:
        ne = 25.0 * mN * jz * (1.0 if h < 6 else xs)
    elif h >= ev_h:
        ne = 12.0 * mE * jz * (1.0 if h >= 18 else xs)
    else:
        ne = 0.0
    ld = -6.0 * mL * jlz * (1.0 if h < 12 else 0.5)
    return rmm.convex_mm_ladder(rn + 0.60 * q0 + ne + ld, cap, cap, 10, rc.LO, rc.HI)

def key(v): return "|".join(f"{x:g}" for x in v)

# ---- cache hours
H = []
for day in sorted(set(B.day)):
    if day < "2025-07-31" or day not in books or day not in cf:
        continue
    prods = json.loads(Path(cf[day]).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    jlz = jlz_of(day)
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat_ew) or not np.isfinite(r.rt):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        H.append(dict(t=t, day=day, h=h, rt=r.rt, q_own=nets[day].get(h, 0.0), cap=cap, jlz=jlz, rn=r.r_hat_ew, b=b, pp=pp, Sb=Sb, Db=Db, live=live))
print("hours", len(H), "days", len({x['day'] for x in H}), H[0]["day"], H[-1]["day"], flush=True)

def run(v, idx=None, cap180=False):
    out = {}
    for i in (range(len(H)) if idx is None else idx):
        x = H[i]
        cap = 180.0 if cap180 else x["cap"]
        out[i] = rc.reclear(x["pp"], x["Sb"], x["Db"], book(v, x["rn"], x["b"], x["h"], cap, x["jlz"]))
    return out

GRID = (0.5, 0.75, 1.0, 1.25, 1.5)
fixed = [BASE]
for ti in range(4):
    for m in GRID:
        if m != 1.0:
            v = list(BASE); v[ti] = m; fixed.append(tuple(v))
fixed += [(1, 1, 1, 1, 8, 18, 1.0), (1, 1, 1, 1, 6, 16, 1.0), (1, 1, 1, 1, 8, 16, 1.0), (1, 1, 1, 1, 8, 16, 0.5), (1, 1, 1, 1, 6, 18, 1.0)]
fixed = list(dict.fromkeys(tuple(float(a) for a in v) for v in fixed))
res = {key(v): run(v) for v in fixed}
pre_idx = [i for i, x in enumerate(H) if x["cap"] == 60.0]
res180 = {key(v): run(v, pre_idx, True) for v in fixed}
print("fixed variants done", len(fixed), flush=True)

T = pd.DataFrame({"t": [x["t"] for x in H], "day": [x["day"] for x in H], "h": [x["h"] for x in H], "rt": [x["rt"] for x in H], "q_own": [x["q_own"] for x in H], "cap": [x["cap"] for x in H]})
def to_cols(res, prefix=""):
    cols = {}
    for k_, o in res.items():
        q = np.full(len(H), np.nan); cp = np.full(len(H), np.nan)
        for i, (a, b_) in o.items():
            q[i], cp[i] = a, b_
        cols[prefix + k_ + "#q"], cols[prefix + k_ + "#cp"] = q, cp
    return cols
T = pd.concat([T, pd.DataFrame(to_cols(res)), pd.DataFrame(to_cols(res180, "@180:"))], axis=1)

# ---- walk-forward selection (k 0.02, real caps), single-term picks composed
K = 0.02
def daily(k_, T_=T, k=K):
    q, cp = T_[k_ + "#q"], T_[k_ + "#cp"]
    return (q * (T_.rt - k * (q - T_.q_own) - cp)).groupby(T_.day).sum()
DP = pd.DataFrame({key(v): daily(key(v)) for v in fixed})
DP.index = pd.to_datetime(DP.index)
months = pd.period_range("2025-11", "2027-09", freq="M")
picks = {}
for mode, grid, win in (("WF", GRID, 90), ("WF-F1", (0.75, 1.0, 1.25), 90), ("WF-F2", GRID, None)):
    for M in months:
        f0 = M.start_time; hi = f0 - pd.Timedelta(days=2); lo = pd.Timestamp("2025-07-31") if win is None else f0 - pd.Timedelta(days=win)
        W = DP[(DP.index >= lo) & (DP.index <= hi)]
        if len(W) < 60:
            continue
        mv = W.mean()
        pick = []
        for ti in range(4):
            best, bs = 1.0, mv[key(BASE)]
            for m in sorted(grid, key=lambda m: abs(m - 1.0)):
                v = list(BASE); v[ti] = m; s_ = mv[key(tuple(float(a) for a in v))]
                if s_ > bs + 1e-9:
                    best, bs = m, s_
            pick.append(best)
        picks[(mode, str(M))] = tuple(pick)
        # single-term WF diagnostics share the same picks (term ti alone)
json.dump({f"{a}:{b}": v for (a, b), v in picks.items()}, open(OUT / "picks.json", "w"), indent=0)
# evaluate composed picks per month
for mode in ("WF", "WF-F1", "WF-F2", "S-N", "S-E", "S-L", "S-D"):
    q = np.full(len(H), np.nan); cp = np.full(len(H), np.nan)
    q8 = np.full(len(H), np.nan); cp8 = np.full(len(H), np.nan)
    for M in months:
        src_mode = "WF" if mode.startswith("S-") else mode
        if (src_mode, str(M)) not in picks:
            continue
        pk = picks[(src_mode, str(M))]
        if mode.startswith("S-"):
            ti = "NELD".index(mode[2]); pv = [1.0] * 4; pv[ti] = pk[ti]; pk = tuple(pv)
        v = tuple(float(a) for a in pk) + (6.0, 18.0, 1.0)
        idx = [i for i, x in enumerate(H) if x["day"][:7] == str(M)]
        o = res[key(v)] if key(v) in res else run(v, idx)
        for i in idx:
            q[i], cp[i] = o[i]
        idx6 = [i for i in idx if H[i]["cap"] == 60.0]
        if idx6:
            o8 = res180[key(v)] if key(v) in res180 else run(v, idx6, True)
            for i in idx6:
                q8[i], cp8[i] = o8[i]
    T[mode + "#q"], T[mode + "#cp"] = q, cp
    T["@180:" + mode + "#q"], T["@180:" + mode + "#cp"] = q8, cp8
    print("mode", mode, "done", flush=True)
T.to_parquet(OUT / "h2h.parquet")
print("saved", OUT / "h2h.parquet", T.shape)
