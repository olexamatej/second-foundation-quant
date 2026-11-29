"""rev_solar eval (frame/books/ladder copied verbatim from research/audit_2a9c2b4/h2h.py). Audit of 2a9c2b4 (ew5-nel-8-44, a=0.60) vs 1dc4ceb (UNI a=0.55) vs 8f4436b book on fresh curves (to 2027-09-01), own orders stripped.
Same machinery as research/rhat_mm_verify/unified/h2h_unified.py, with:
  - own books from the complete VM log /tmp/sf_r3x/fresh/pnl_vm.jsonl (the local runs/live log ends 2027-04-04)
  - outlook/DA/RT from GET caches /tmp/sfrefit/rd_*.json, gaps filled from the fresh R3 CSV (installed MW ffilled)
  - harness base rebuilt into /tmp/audit2a9/h/base.parquet (to 2027-09-15)
  - every variant also at cap 180 on 60 MW-era days ("@180")
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
Path("/tmp/rev_solar").mkdir(exist_ok=True); p = Path("/tmp/rev_solar/new_rmm.py"); p.write_text(src)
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
B = pd.read_parquet("/tmp/audit2a9/h/base.parquet").set_index("t")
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
GRID = [("m5", "mean", 5.0), ("m10", "mean", 10.0), ("m20", "mean", 20.0), ("b5", "best", 5.0), ("b10", "best", 10.0), ("b20", "best", 20.0),
        ("F1da", "da", 10.0), ("F2l17", "l17", 10.0),
        ("n5", "mean", -5.0), ("n10", "mean", -10.0), ("n20", "mean", -20.0), ("nb5", "best", -5.0), ("nb10", "best", -10.0), ("nb20", "best", -20.0),
        ("nF1da", "da", -10.0), ("nF2l17", "l17", -10.0)]
Z = pd.read_parquet(ROOT / "data/rev_solar/zday.parquet"); Z.index = pd.to_datetime(Z.index).strftime("%Y-%m-%d")
SIG = pd.read_parquet(ROOT / "data/rev_solar/signal.parquet")
def variants(r, b, h, cap, jlz, day, t):
    q0 = q_live(b, h, cap); jz = b.jz
    ne = (25.0 * jz if h < 6 else 12.0 * jz if h >= 18 else 0.0)
    ld = -6.0 * jlz * (1.0 if h < 12 else 0.5)
    c0 = r.r_hat_ew + 0.60 * q0 + ne + ld
    w = float(SIG.w.get(t, 0.0)); w = w if np.isfinite(w) else 0.0
    out = {"NEW": lad(c0, cap, 8.0, 44.0)}
    for n, src_, c in GRID:
        out[n] = lad(c0 + c * float(Z.loc[day, src_]) * w, cap, 8.0, 44.0)
    return q0, out


rows = []
for day in sorted(set(B.day)):
    if day < "2025-07-31" or day not in books or day not in Z.index or not np.isfinite(Z.loc[day, "mean"]):
        continue
    f = cf.get(day)
    if not f:
        continue
    prods = json.loads(Path(f).read_text())["products"]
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
        rr = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, r_hat_ew=r.r_hat_ew, jz=b.jz, jlz=jlz, q_own=nets[day].get(h, 0.0))
        for tag, cp_ in (("", cap), ("@180", 180.0)):
            if tag and cap == 180.0:
                continue
            q0, C = variants(r, b, h, cp_, jlz, day, t)
            for n, o in C.items():
                q, cpx = rc.reclear(pp, Sb, Db, o)
                rr[n + tag + "|q"], rr[n + tag + "|cp"] = q, cpx
        rows.append(rr)
R = pd.DataFrame(rows); R.to_parquet("/tmp/rev_solar/eval.parquet"); R.to_parquet(ROOT / "data/rev_solar/eval.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max())
