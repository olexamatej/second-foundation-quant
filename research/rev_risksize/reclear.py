"""rev_risksize re-clear (derived from research/audit_2a9c2b4/h2h.py). Audit of 2a9c2b4 (ew5-nel-8-44, a=0.60) vs 1dc4ceb (UNI a=0.55) vs 8f4436b book on fresh curves (to 2027-09-01), own orders stripped.
Same machinery as research/rhat_mm_verify/unified/h2h_unified.py, with:
  - own books from the complete VM log /tmp/sf_r3x/fresh/pnl_vm.jsonl (the local runs/live log ends 2027-04-04)
  - outlook/DA/RT from GET caches /tmp/sfrefit/rd_*.json, gaps filled from the fresh R3 CSV (installed MW ffilled)
  - harness base = copy of /tmp/sf_dh_fresh/h/base.parquet (to 2027-09-22) in data/rev_risksize/
  - every variant also at cap 180 on 60 MW-era days ("@180")
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
OUT = ROOT / "data/rev_risksize"; p = OUT / "new_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("uni_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT
from bot.features import DA_WEIGHTS, PROVIDERS

# ---- frame: rd caches + R3 CSV fill
df = rc.frame()
c = pd.read_csv("/tmp/sf_r3x/data/r3.csv")
c["delivery_utc"] = pd.to_datetime(c.delivery_utc, utc=True)
c = c[~c.delivery_utc.isin(df.delivery_utc)].dropna(subset=["market.spread_eur_mwh"]).copy()
if len(c):
    add = pd.DataFrame({"delivery_utc": list(c.delivery_utc)})
    for g in ("wind", "solar", "load"):
        F = np.array([json.loads(x) for x in c[f"forecasts.{g}.forecasters_mw"]], float)
        for i, pr in enumerate(PROVIDERS):
            add[f"{g}_{pr}"] = F[:, i]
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
print("frame", df.delivery_utc.min(), df.delivery_utc.max(), "csv-filled rows", len(c), flush=True)


def ew_bias(df, tgt_col, pred_col, days=21, prior=2.0, hl=5.0):
    """2a9c2b4 _causal_r_bias: gate D-1 12:00, hours with t+1h<=gate within `days`, weights 0.5**(age_from_gate/hl)."""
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
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))
df["r_hat_ew"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

# ---- own books from the complete VM log
books, nets, strat, actual = {}, {}, {}, {}
import itertools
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
    books[r["day"]], nets[r["day"]], strat[r["day"]], actual[r["day"]] = b, n, r["strategy"], r["pnl_eur"]


# load_forecaster_2 midnight jump per day
B = pd.read_parquet(OUT / "base.parquet").set_index("t")
cf = rc.curves()
L2 = F["load_forecaster_2"]
def jlz_of(day):
    a = L2.get(pd.Timestamp(day + " 00:00", tz="UTC")); b = L2.get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    if a is None or b is None or not np.isfinite(a) or not np.isfinite(b):
        return 0.0
    return float(np.clip((a - b) / 1200.0, -4, 4))

mkt = lambda q: [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
def q_live(r, h, cap):
    if h < 6:
        q = 40.0 * r.jz
    else:
        S = r.S if np.isfinite(r.S) else 0.0
        q = 0.025 * S / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.jw
    return float(np.clip(q, -cap, cap))
def lad(center, cap, ms, me):
    rmm.M_START, rmm.M_END = ms, me
    return rmm.convex_mm_ladder(center, cap, cap, 10, rc.LO, rc.HI)
LAM = (0.0, 0.25, 0.5, 0.75, 1.0)  # 0 = 12/62 (WIDE), 1 = 8/44 (LIVE)
def variants(r, b, h, cap, jlz):
    q0 = q_live(b, h, cap); jz = b.jz
    ne = (25.0 * jz if h < 6 else 12.0 * jz if h >= 18 else 0.0)
    ld = -6.0 * jlz * (1.0 if h < 12 else 0.5)
    c = r.r_hat_ew + 0.60 * q0 + ne + ld
    out = {f"L{i}": lad(c, cap, 12.0 - 4.0 * l, 62.0 - 18.0 * l) for i, l in enumerate(LAM)}
    q0c = q_live(b, h, cap * 2 / 3)
    out["LIVEc"] = lad(r.r_hat_ew + 0.60 * q0c + ne + ld, cap * 2 / 3, 8.0, 44.0)
    return q0, out

rows, ladrows = [], []
SKIP = {}
for day in sorted(set(B.day)):
    if day < "2025-07-31" or day not in books:
        continue
    f = cf.get(day)
    prods = json.loads(Path(f).read_text())["products"] if f else None
    cap = 180.0 if day >= rc.R180 else 60.0
    jlz = jlz_of(day)
    if prods is None:  # no curves: ladder-only check vs live book (2a9c2b4 live days)
        if False:
            for h in range(24):
                t = pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=h)
                if t not in F.index or t not in B.index or not np.isfinite(F.loc[t].r_hat_ew):
                    continue
                q0, C = variants(F.loc[t], B.loc[t], h, cap, jlz)
                live = books[day].get(h, [])
                ladrows.append(dict(day=day, h=h, sim_nb=sum(v for sd, _, v in C["L4"] if sd == "buy"), own_nb=sum(v for sd, _, v in live if sd == "buy"),
                                    sim_pb=max([p_ for sd, p_, _ in C["L4"] if sd == "buy"], default=np.nan), own_pb=max([p_ for sd, p_, _ in live if sd == "buy"], default=np.nan),
                                    sim_ps=min([p_ for sd, p_, _ in C["L4"] if sd == "sell"], default=np.nan), own_ps=min([p_ for sd, p_, _ in live if sd == "sell"], default=np.nan)))
        continue
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat) or not np.isfinite(r.r_hat_ew) or not np.isfinite(r.rt):
            SKIP[(day[:7], "nan_rhat" if not np.isfinite(r.r_hat) else "nan_ew" if not np.isfinite(r.r_hat_ew) else "nan_rt")] = SKIP.get((day[:7], "nan_rhat" if not np.isfinite(r.r_hat) else "nan_ew" if not np.isfinite(r.r_hat_ew) else "nan_rt"), 0) + 1
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        rr = dict(t=t, day=day, h=h, rt=r.rt, q_own=nets[day].get(h, 0.0), actual=actual[day], jlz=jlz)
        q0, C = variants(r, b, h, cap, jlz)
        C["OWN"] = live
        rr["jz"] = b.jz
        for n, o in C.items():
            q, cpx = rc.reclear(pp, Sb, Db, o)
            rr[n + "|q"], rr[n + "|cp"] = q, cpx
        rows.append(rr)

R = pd.DataFrame(rows); R.to_parquet(OUT / "rows.parquet")
F[["rt", "r_hat_ew"]].reset_index().to_parquet(OUT / "hourly.parquet")
print("skips", sorted(SKIP.items()))
print("days", R.day.nunique(), R.day.min(), R.day.max(), "ladder-check days", len({x["day"] for x in ladrows}))
