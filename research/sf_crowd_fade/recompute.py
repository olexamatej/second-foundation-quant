"""sf_crowd_fade copy of research/sf_r5_nh/recompute.py (round data /tmp/sfrefit; feeds fall back to /tmp/sfrefit2/feeds_D gate-filtered when data/live_forecasts/D is missing; output out/shat_full.parquet). Offline walk-forward Ŝ with the CURRENT live config (bot/strategy.py -> v2rs/v2rb: lag1 on, drift K 0.5,
thermal_merit on, wind_level off, solar off). Reuses the bot's own code: v2r.predict, v2rb.drift_shift (core_b
store, recorded walk-forward from our own Ŝ_v2r, seeded as live), thermal_merit.spread_adjustment.
Brief per day = what bot/run.py feeds: products, simulated gate D-1 12:00, 60 MW/10 orders, outlook (round data),
_forecasts/_notices (data/live_forecasts, gate-filtered). Spreads = history + live market rows ending <= gate.
Output data/shat_full.parquet (not committed): one row per hour, s_v2 / s_v2r / drift / thermal / s_final + logged."""
import glob, json, os, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_dhat.jsonl")[1]
from bot import _v1_core as v1, strategy_v2r as v2r, _v2rb_core as core_b, thermal_merit, strategy_v2rb as rb
assert rb.K == 0.5 and not rb.SOLAR

out_ = {}
mk = {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    r = json.load(open(f))
    for o in r["outlook"]:
        out_[pd.Timestamp(o["delivery_utc"]).tz_convert("UTC")] = o
    for m in r["market"]:
        if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
            mk[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = (m["settlement_price_eur_mwh"] - m["day_ahead_price_eur_mwh"], m["day_ahead_price_eur_mwh"])
live_sp = pd.DataFrame([(t, s, d) for t, (s, d) in mk.items()], columns=["delivery_utc", "spread", "da"]).sort_values("delivery_utc")
hist = v1.load_history()
hist_sp = pd.DataFrame({"delivery_utc": hist["delivery_utc"], "spread": hist["spread_eur_mwh"], "da": hist["day_ahead_price_eur_mwh"]})
allsp = pd.concat([hist_sp, live_sp]).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)

lc = ROOT / "data/live_forecasts"; FD = Path("/tmp/sfrefit2")
days = pd.date_range("2025-01-01", sys.argv[1] if len(sys.argv) > 1 else "2026-02-18", freq="D", tz="UTC")
rows, t0 = [], time.time()
for D in days:
    prods = [D + pd.Timedelta(hours=h) for h in range(24)]
    if not all(p in out_ for p in prods):
        continue
    gate = D - pd.Timedelta(hours=12)
    brief = {"delivery_day": str(D.date()), "simulated_gate_at": gate.isoformat(), "products": [p.isoformat() for p in prods],
             "order_constraints": {"max_buy_mw_per_product": 60.0, "max_sell_mw_per_product": 60.0,
                                   "max_orders_per_side_per_product": 10, "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 4000.0},
             "outlook": [out_[p] for p in prods]}
    fp = lc / f"{D.date()}.json"
    if fp.exists():
        j = json.load(open(fp)); brief["_forecasts"], brief["_notices"] = j["forecasts"], j["notices"]
    elif (FD / f"feeds_{D.date()}.json").exists():
        j = json.load(open(FD / f"feeds_{D.date()}.json"))
        brief["_forecasts"] = [r for r in j["fc"] if pd.Timestamp(r["create_date_utc"]) <= gate]
        brief["_notices"] = [r for r in j["nt"] if pd.Timestamp(r["published_utc"]) <= gate]
    sp = allsp[allsp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
    pred = v2r.predict(brief, sp)
    if pred is None:
        continue
    drift = rb.drift_shift(brief, sp, pred)
    try:
        th = thermal_merit.spread_adjustment(brief, sp)
    except Exception:
        th = np.zeros(24)
    rows.append(pd.DataFrame({"delivery_utc": pd.to_datetime(pred["delivery_utc"], utc=True), "day": str(D.date()),
                              "s_v2": pred["s_v2"].to_numpy(float), "s_v2r": pred["s_hat"].to_numpy(float),
                              "drift": float(drift or 0.0), "thermal": th, "feeds": fp.exists() or (FD / f"feeds_{D.date()}.json").exists()}))
    if len(rows) % 50 == 0: print(D.date(), f"{time.time()-t0:.0f}s", flush=True)
df = pd.concat(rows, ignore_index=True)
df["s_final"] = df.s_v2r + df.drift + df.thermal
def lg(p):
    x = pd.DataFrame([json.loads(l) for l in open(p)]); x["t"] = pd.to_datetime(x.delivery_utc, utc=True)
    return x.drop_duplicates("t", keep="last").set_index("t").s_hat
vm, loc = lg("/tmp/sfm/v2rb_shat.jsonl"), lg(ROOT / "runs/live/v2rb_shat.jsonl")
logged = pd.concat([vm[vm.index < "2025-10-15"], loc[loc.index >= "2025-11-09"]])
logged = pd.concat([logged, loc[(loc.index < "2025-10-15") & ~loc.index.isin(logged.index)]]).sort_index()
df["logged_v2r"] = df.delivery_utc.map(logged)
df["spread"] = df.delivery_utc.map(allsp.set_index("delivery_utc").spread)
df.to_parquet(Path(__file__).resolve().parent / "out/shat_full.parquet"); print(len(df), df.day.nunique(), f"{time.time()-t0:.0f}s")
