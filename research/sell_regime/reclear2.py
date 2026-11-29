"""v2 DA-curve re-clear of the regime grid over the CURRENT master book (bot @ 2a9c2b4 == master: ew5-nel-8-44, alpha 0.60).
Book per product (as research/audit_2a9c2b4/h2h.py "NEW", validated there: sim vs live ladder buy MW corr 1.0000):
  q0 = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night q0 = 40*z
  ladder = convex_mm_ladder(R_hat_ew + 0.60*q0' + night/eve wind extra + load jump, cap 180, M 8..44)
  candidate: q0' = action(q0) on flagged days (A1/A2/A3 as proxy2.py); base: q0' = q0.
Own logged book stripped from the released curve, candidate re-inserted, all 24 h. PnL_h = q*(rt - k*(q - q_own) - cp).
Inputs: curves data/orders_decode+sf_shadow (to 2027-09-21), own books /tmp/sf_r3x/fresh/pnl_vm.jsonl (to 09-21),
outlook /tmp/sfrefit rd caches + mirror CSV fill, pre-tilt S /tmp/sell_regime/base.parquet (ends 2027-09-15 11:00), so
the scored window is 2027-04-05..09-14.
  .venv/bin/python -I research/sell_regime/reclear2.py > research/sell_regime/out_reclear2.txt
"""
import importlib.util, itertools, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_regime2")
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = TMP / "master_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("master_rmm", p); rmm = importlib.util.module_from_spec(sp)
sp.loader.exec_module(rmm); rmm.ROOT = ROOT
assert rmm.VERSION == "ew5-nel-8-44"
spec = importlib.util.spec_from_file_location("h2h_defs", ROOT / "research/audit_2a9c2b4/h2h.py")
import ast
_t = ast.parse((ROOT / "research/audit_2a9c2b4/h2h.py").read_text())
_ns = {"np": np, "pd": pd}
exec(compile(ast.Module([n for n in _t.body if isinstance(n, ast.FunctionDef) and n.name == "ew_bias"], []), "h2h", "exec"), _ns)
ew_bias = _ns["ew_bias"]
from bot.features import DA_WEIGHTS, PROVIDERS

df = rc.frame()
c = pd.read_csv(ROOT / "data/mirror/r3.csv")
c["delivery_utc"] = pd.to_datetime(c.delivery_utc, utc=True)
c = c[~c.delivery_utc.isin(df.delivery_utc)].dropna(subset=["market.spread_eur_mwh"]).copy()
if len(c):
    add = pd.DataFrame({"delivery_utc": list(c.delivery_utc)})
    for g in ("wind", "solar", "load"):
        Fm = np.array([json.loads(x) for x in c[f"forecasts.{g}.forecasters_mw"]], float)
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
print("frame", df.delivery_utc.min(), df.delivery_utc.max(), "mirror-filled rows", len(c), flush=True)
vm = rc.core.fitted(int(rc.core.training_arrays()["t"].max()) + 1, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat_ew"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

books, nets = {}, {}
for line in itertools.chain(open(ROOT / "runs/live/pnl.jsonl"), open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")):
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

B = pd.read_parquet("/tmp/sell_regime/base.parquet").drop_duplicates("t", keep="last").set_index("t")
G = pd.read_parquet(TMP / "flags.parquet"); G.index = G.index.strftime("%Y-%m-%d")
cf = rc.curves(); L2 = F["load_forecaster_2"]; CAP = 180.0


def jlz_of(day):
    a = L2.get(pd.Timestamp(day + " 00:00", tz="UTC")); b = L2.get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    if a is None or b is None or not np.isfinite(a) or not np.isfinite(b):
        return 0.0
    return float(np.clip((a - b) / 1200.0, -4, 4))


def q_live(b, h):
    if h < 6:
        return float(np.clip(40.0 * b.jz, -CAP, CAP))
    S = b.S if np.isfinite(b.S) else 0.0
    return float(np.clip(0.025 * S / 0.039 + 2.0 * b.sh + 80.0 * b.jz * b.jw, -CAP, CAP))


def act(q, a, fs, fb):
    if a == "A1":
        q = 0.5 * q if (fs and q > 0) else q
    elif a == "A2":
        q = q - 20 if fs else q
    elif a == "A3":
        q = q + (-20 if fs and not fb else 0) + (20 if fb and not fs else 0)
    return float(np.clip(q, -CAP, CAP))


def lad(center):
    return rmm.convex_mm_ladder(center, CAP, CAP, 10, rc.LO, rc.HI)


CANDS = [f"{s}-{a}" for s in ("S1", "S2", "S3", "S4") for a in ("A1", "A2", "A3")] + ["S5-A1", "S5-A2"]
rows = []
for day, f in sorted(cf.items()):
    if day < "2027-04-05" or day not in books or day not in G.index:
        continue
    g = G.loc[day]; lab = g.r; jlz = jlz_of(day)
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not (np.isfinite(r.r_hat_ew) and np.isfinite(r.rt)):
            continue
        q0 = q_live(b, h); jz = b.jz
        extra = (25.0 * jz if h < 6 else 12.0 * jz if h >= 18 else 0.0) - 6.0 * jlz * (1.0 if h < 12 else 0.5)
        pp = np.asarray(pr["price_eur_mwh"], float)
        S_ = np.asarray(pr["cumulative_supply_mw"], float); D_ = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S_, D_, live)
        C = {"OWN": live, "BASE": lad(r.r_hat_ew + 0.60 * q0 + extra)}
        for cn in CANDS:
            s_, a = cn.split("-")
            C[cn] = lad(r.r_hat_ew + 0.60 * act(q0, a, bool(g[f"{s_}_sell"]), bool(g[f"{s_}_buy"])) + extra)
        for a in ("A1", "A3"):
            C[f"ORACLE-{a}"] = lad(r.r_hat_ew + 0.60 * act(q0, a, lab <= -0.8, lab >= 0.8) + extra)
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), lab=lab)
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rows2.parquet")
full = R.groupby("day").size() == 24
R = R[R.day.isin(full[full].index)]
print(f"re-clear rows {len(R)}, full-24h days {R.day.nunique()}, {R.day.min()}..{R.day.max()}")
print(f"sanity OWN re-clear vs logged fill: corr {np.corrcoef(R['OWN|q'], R.q_own)[0, 1]:.4f}, "
      f"mean|d| {np.abs(R['OWN|q'] - R.q_own).mean():.3f} MW; cp vs DA mean|d| {np.abs(R['OWN|cp'] - R.da).mean():.3f}")


def daily(nm, k):
    q, cp = R[nm + "|q"], R[nm + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
    mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
    return dict(n=len(x), mean=x.mean(), t=t, ex5=x.drop(x.nlargest(5).index).mean(), worst=x.min(),
                mo=" ".join(f"{p.month:02d}:{v:+.0f}" for p, v in mo.items()))


def fmt(s):
    return f"n{s['n']:3d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+7.0f} worst {s['worst']:+8.0f} | {s['mo']}"


W = [("04-05..09-14 (all)", "2027-04-05", "2027-09-15"), ("  04-05..06-30", "2027-04-05", "2027-07-01"),
     ("  OOS 07-01..09-14", "2027-07-01", "2027-09-15")]
lab_d = R.groupby("day").lab.first()
out = []
for k in (0.02, 0.0087, 0.028):
    b0 = daily("BASE", k)
    print(f"\n===== k={k}  (BASE vs OWN logged: {daily('OWN', k).mean():+.0f}/d own, {b0.mean():+.0f}/d base)")
    for wl, a, b in W:
        sel = lambda x: x[(x.index >= a) & (x.index < b)]
        print(f"--- {wl} | base: {fmt(st(sel(b0)))}")
        for cn in CANDS + ["ORACLE-A1", "ORACLE-A3"]:
            dl = sel(daily(cn, k) - b0)
            s_ = st(dl); out.append(dict(k=k, win=wl.strip(), cand=cn, **s_))
            lb = lab_d.reindex(dl.index)
            print(f"    {cn:10s} {fmt(s_)} | on sell days {dl[lb <= -0.8].mean():+.0f} buy {dl[lb >= 0.8].mean():+.0f}")
pd.DataFrame(out).to_csv(TMP / "reclear2.csv", index=False)
