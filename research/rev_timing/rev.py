"""rev_timing re-clear: live 2a9c2b4 NEW book vs NEW + walk-forward revision terms (pre-registered in README §2).

  nice .venv/bin/python -I research/rev_timing/rev.py   -> data/rev_timing/rev.parquet (hourly q/cp per arm), gam.parquet
Machinery copied from research/audit_2a9c2b4/h2h.py (frame, r_hat_ew, own-book strip, NEW center/ladder), real caps only.
"""
import importlib.util, itertools, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
OUT = ROOT / "data/rev_timing"
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = OUT / "new_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("uni_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT
from bot.features import DA_WEIGHTS, PROVIDERS
src_h = (ROOT / "research/audit_2a9c2b4/h2h.py").read_text()
exec(src_h[src_h.index("def ew_bias"):src_h.index("vm = rc.core.fitted")])   # defines ew_bias exactly as the audit

END = "2027-07-01"   # vintage coverage
df = rc.frame()
c = pd.read_csv("/tmp/sf_r3x/data/r3.csv"); c["delivery_utc"] = pd.to_datetime(c.delivery_utc, utc=True)
c = c[~c.delivery_utc.isin(df.delivery_utc)].dropna(subset=["market.spread_eur_mwh"]).copy()
if len(c):
    add = pd.DataFrame({"delivery_utc": list(c.delivery_utc)})
    for g in ("wind", "solar", "load"):
        F_ = np.array([json.loads(x) for x in c[f"forecasts.{g}.forecasters_mw"]], float)
        for i, pr in enumerate(PROVIDERS):
            add[f"{g}_{pr}"] = F_[:, i]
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
vm = rc.core.fitted(int(rc.core.training_arrays()["t"].max()) + 1, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat_ew"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

# ---- vintages, gate-asserted in vintages.py; check brief outlook == v11 on this frame too
V = pd.read_parquet(OUT / "vint.parquet")
j = F.index.intersection(V.index)
print("frame wind_da vs v11 blend, mean |diff| MW:", float((F.loc[j, "wind_da"] - V.loc[j, "wind_v11"]).abs().mean()), "on", len(j), "h")

# ---- jz for every day (needed for training rows before base.parquet starts): own computation, checked vs base.jz
wmean = F[[f"wind_{p}" for p in PROVIDERS]].mean(axis=1)
B = pd.read_parquet("/tmp/audit2a9/h/base.parquet").set_index("t")
jz_day = {}
for t0 in F.index[F.index.hour == 0]:
    t1 = t0 - pd.Timedelta(hours=1)
    if t1 in wmean.index:
        jz_day[t0.strftime("%Y-%m-%d")] = float((wmean[t0] - wmean[t1] - 300.0) / 2300.0)
chk = pd.DataFrame({"b": B.groupby("day").jz.first(), "m": pd.Series(jz_day)}).dropna()
print(f"jz own vs base: n {len(chk)} max|diff| {np.abs(chk.b - chk.m).max():.2e}")
L2 = F["load_forecaster_2"]
def jlz_of(day):
    a = L2.get(pd.Timestamp(day + " 00:00", tz="UTC")); b = L2.get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    if a is None or b is None or not np.isfinite(a) or not np.isfinite(b):
        return 0.0
    return float(np.clip((a - b) / 1200.0, -4, 4))
F["jz"] = F.day.map(jz_day).astype(float)
F["jlz"] = F.day.map({dd: jlz_of(dd) for dd in F.day.unique()})
h = F.index.hour.to_numpy()
F["nej"] = np.where(h < 6, 25.0, np.where(h >= 18, 12.0, 0.0)) * F.jz
F["ldj"] = -6.0 * F.jlz * np.where(h < 12, 1.0, 0.5)
F["y"] = F.rt - (F.r_hat_ew + F.nej + F.ldj)
for col in V.columns:
    if col.startswith("rev"):
        F[col] = V[col].reindex(F.index)

# ---- walk-forward gamma (expanding, days <= D-2, >= 90 training days), per arm
TECHS = ("wind", "load", "solar")
ARMS = {"P1": ("rev19", TECHS), "P2": ("rev03", TECHS), "F1": ("rev19", ("wind",))}
days_all = sorted(F.day.unique())
gam = {}
for arm, (pre, techs) in ARMS.items():
    cols = [f"{pre}_{t}" for t in techs]
    G = F[["day", "y"] + cols].dropna()
    G = G[G.day >= "2025-01-01"]
    X = np.column_stack([np.ones(len(G))] + [G[c].to_numpy() for c in cols]); yv = G.y.to_numpy()
    per = {}
    for dd, idx in G.groupby("day").indices.items():
        per[dd] = (X[idx].T @ X[idx], X[idx].T @ yv[idx])
    k = X.shape[1]; XX, Xy, n, out = np.zeros((k, k)), np.zeros(k), 0, {}
    tr = sorted(per)
    i = 0
    for D in days_all:
        lim = (pd.Timestamp(D) - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
        while i < len(tr) and tr[i] <= lim:
            XX += per[tr[i]][0]; Xy += per[tr[i]][1]; n += 1; i += 1
        out[D] = np.linalg.solve(XX + 1e-6 * np.eye(k), Xy)[1:] if n >= 90 else np.zeros(k - 1)
    gam[arm] = (cols, out)
GD = pd.DataFrame({f"{a}_{c}": {D: g[i] for D, g in o.items()} for a, (cs, o) in gam.items() for i, c in enumerate(cs)})
GD.to_parquet(OUT / "gam.parquet")
print("gamma (EUR/MWh per GW) at selected days:"); print(GD.loc[[x for x in ("2025-07-31", "2025-11-01", "2026-04-01", "2026-11-23", "2027-04-01", "2027-07-01") if x in GD.index]].round(2).to_string())

def shift(arm, r, day):
    cols, out = gam[arm]; g = out[day]
    v = np.array([r[c] for c in cols], float)
    return float(g @ v) if np.isfinite(v).all() else 0.0

# ---- own books
books, nets, actual = {}, {}, {}
for line in itertools.chain(open(ROOT / "runs/live/pnl.jsonl"), open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")):
    try:
        r = json.loads(line)
    except Exception:
        continue
    if r.get("voided_by"):
        continue
    b, n = {}, {}
    for x in r.get("hours") or []:
        hh = int(x["hour"])
        b.setdefault(hh, []).append((x["side"], float(x["price"]), float(x["mw"])))
        n[hh] = n.get(hh, 0.0) + (1 if x["side"] == "buy" else -1) * float(x.get("filled") or 0.0)
    books[r["day"]], nets[r["day"]], actual[r["day"]] = b, n, r["pnl_eur"]

def q_live(b, hh, cap):
    if hh < 6:
        q = 40.0 * b.jz
    else:
        S = b.S if np.isfinite(b.S) else 0.0
        q = 0.025 * S / 0.039 + 2.0 * b.sh + 80.0 * b.jz * b.jw
    return float(np.clip(q, -cap, cap))
def lad(center, cap):
    rmm.M_START, rmm.M_END = 8.0, 44.0
    return rmm.convex_mm_ladder(center, cap, cap, 10, rc.LO, rc.HI)

cf = rc.curves(); rows = []
for day in sorted(set(B.day)):
    if day < "2025-07-31" or day > END or day not in books or day not in cf:
        continue
    prods = json.loads(Path(cf[day]).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); hh = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat_ew) or not np.isfinite(r.rt):
            continue
        # book side uses base.jz exactly as the audit (differs from own jz only on 2025-07-31, where base has NaN->0)
        nej = (25.0 * b.jz if hh < 6 else 12.0 * b.jz if hh >= 18 else 0.0)
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); Dm = np.asarray(pr["cumulative_demand_mw"], float)
        Sb, Db = rc.strip(pp, S, Dm, books[day].get(hh, []))
        q0 = q_live(b, hh, cap)
        c0 = r.r_hat_ew + 0.60 * q0 + nej + r.ldj
        sh = {a: shift(a, r, day) for a in ARMS}
        C = {"NEW": c0, "P1": c0 + sh["P1"], "P2": c0 + sh["P2"], "F1": c0 + sh["F1"], "F2": c0 + 0.5 * sh["P1"]}
        rr = dict(t=t, day=day, h=hh, rt=r.rt, q_own=nets[day].get(hh, 0.0), actual=actual[day], **{f"sh_{a}": v for a, v in sh.items()})
        for n_, cen in C.items():
            q, cpx = rc.reclear(pp, Sb, Db, lad(cen, cap)); rr[n_ + "|q"], rr[n_ + "|cp"] = q, cpx
        q, cpx = rc.reclear(pp, Sb, Db, books[day].get(hh, [])); rr["OWN|q"], rr["OWN|cp"] = q, cpx
        rows.append(rr)
R = pd.DataFrame(rows); R.to_parquet(OUT / "rev.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max())
