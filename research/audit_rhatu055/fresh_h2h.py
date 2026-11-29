"""Audit of 1dc4ceb (UNI a=0.55) vs 8f4436b book on fresh curves (to 2027-07-30), own orders stripped.
Same machinery as research/rhat_mm_verify/unified/h2h_unified.py, with:
  - own books from the complete VM log /tmp/sf_r3x/fresh/pnl_vm.jsonl (the local runs/live log ends 2027-04-04)
  - outlook/DA/RT from GET caches /tmp/sfrefit/rd_*.json, gaps filled from the fresh R3 CSV (installed MW ffilled)
  - harness base rebuilt into /tmp/audit055/h/base.parquet (to 2027-08-01)
  - every variant also at cap 180 on 60 MW-era days ("@180")
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "1dc4ceb:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = Path("/tmp/audit055/uni_rmm.py"); p.write_text(src)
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

vm = rc.core.fitted(int(rc.core.training_arrays()["t"].max()) + 1, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))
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

B = pd.read_parquet("/tmp/audit055/h/base.parquet").set_index("t")
cf = rc.curves()
mkt = lambda q: [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]

def q_live(r, h, cap):
    if h < 6:
        q = 40.0 * r.jz
    else:
        S = r.S if np.isfinite(r.S) else 0.0
        q = 0.025 * S / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.jw
    return float(np.clip(q, -cap, cap))

rows = []
for day, f in sorted(cf.items()):
    if day < "2025-07-31" or day not in books:
        continue
    prods = json.loads(Path(f).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat) or not np.isfinite(r.rt):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        rr = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, r_hat=r.r_hat, q_own=nets[day].get(h, 0.0), strat=strat[day], actual=actual[day])
        for tag, cp_ in (("", cap), ("@180", 180.0)):
            if tag and cap == 180.0:
                continue
            q0 = q_live(b, h, cp_)
            uni = lambda a, q=q0, c=cp_: rmm.convex_mm_ladder(r.r_hat + a * q, c, c, 10, rc.LO, rc.HI)
            C = {"CUR": mkt(q0), "UNI.35": uni(0.35), "UNI.55": uni(0.55), "UNI.75": uni(0.75), "UNI1.0": uni(1.0), "MM0": uni(0.0)}
            if not tag:
                C["OWN"] = live
                rr["qlive"] = q0
            for n, o in C.items():
                q, cpx = rc.reclear(pp, Sb, Db, o)
                rr[n + tag + "|q"], rr[n + tag + "|cp"] = q, cpx
            if not tag:
                o = uni(0.55)
                rr["UNI.55|nb"] = sum(v for sd, _, v in o if sd == "buy"); rr["UNI.55|ns"] = sum(v for sd, _, v in o if sd == "sell")
                rr["OWN|nb"] = sum(v for sd, _, v in live if sd == "buy"); rr["OWN|ns"] = sum(v for sd, _, v in live if sd == "sell")
                rr["UNI.55|pb"] = max([pz for sd, pz, _ in o if sd == "buy"], default=np.nan)
                rr["OWN|pb"] = max([pz for sd, pz, _ in live if sd == "buy"], default=np.nan)
        rows.append(rr)

R = pd.DataFrame(rows); R.to_parquet("/tmp/audit055/h2h_fresh.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max())
