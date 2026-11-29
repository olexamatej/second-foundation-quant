"""R2V4: copy of research/sf_r5_nh/recompute.py with variants. Walk-forward Ŝ, live config, feeds attached
from data/live_forecasts (gate-filtered as bot/run.py does) -- NOT via sf_harness market_eval (seen<=first_seen bug).
Records whether the full extras branch was used (core_r.fitted called with extras=True) per day.
variant: base | nofeeds (no _forecasts/_notices: extras off + thermal overlay inert) | nothermal (feeds on, overlay off)
         | seas2 (seasonal_k=2 prior, as sf_harness/strategies/crowd_adapt.py)
Run: .venv/bin/python -I research/deep_audit/r2v_R2V4/recompute.py VARIANT [END]
Output: /tmp/r2v_R2V4/shat_VARIANT.parquet"""
import glob, json, os, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_dhat.jsonl")[1]
from bot import _v1_core as v1, strategy_v2r as v2r, _v2rb_core as core_b, thermal_merit, strategy_v2rb as rb, _v2r_core as core_r
assert rb.K == 0.5 and not rb.SOLAR
VAR = sys.argv[1]
END = sys.argv[2] if len(sys.argv) > 2 else "2026-04-25"
# isolate drift store per process
used = {}
_orig_fitted = core_r.fitted
def fitted_spy(cutoff, extras, lam):
    used["extras"] = bool(extras); return _orig_fitted(cutoff, extras, lam)
core_r.fitted = fitted_spy
if VAR == "seas2":
    from bot import strategy_v2rss as v2rss
    cl, beta = v2rss.coefficients(2)
    def _prior(t):
        idx = pd.DatetimeIndex(pd.to_datetime(pd.Series(t), utc=True))
        return np.zeros(0) if len(idx) == 0 else cl * (v2rss._harm(idx.floor("D"), 2) @ np.asarray(beta))
    op, orr, ost = v2r.predict, core_b.record, core_b.store
    v2r.predict = lambda *a, **k: (None if (p := op(*a, **k)) is None else p.assign(s_hat=p["s_hat"].to_numpy(float) + _prior(p["delivery_utc"])))
    core_b.record = lambda d, s: orr(d, np.asarray(s, float) - _prior(d))
    def _st():
        s = ost(); return s + _prior(s.index) if len(s) else s
    core_b.store = _st
out_, mk = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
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
lc = ROOT / "data/live_forecasts"
rows, t0 = [], time.time()
for D in pd.date_range("2025-01-01", END, freq="D", tz="UTC"):   # warm drift store from 2025-01-01 as live
    prods = [D + pd.Timedelta(hours=h) for h in range(24)]
    if not all(p in out_ for p in prods):
        continue
    gate = D - pd.Timedelta(hours=12)
    brief = {"delivery_day": str(D.date()), "simulated_gate_at": gate.isoformat(), "products": [p.isoformat() for p in prods],
             "order_constraints": {"max_buy_mw_per_product": 60.0, "max_sell_mw_per_product": 60.0,
                                   "max_orders_per_side_per_product": 10, "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 4000.0},
             "outlook": [out_[p] for p in prods]}
    fp = lc / f"{D.date()}.json"
    if fp.exists() and VAR != "nofeeds":
        j = json.load(open(fp)); brief["_forecasts"], brief["_notices"] = j["forecasts"], j["notices"]
    sp = allsp[allsp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
    used.clear()
    pred = v2r.predict(brief, sp)
    if pred is None:
        continue
    ext = used.get("extras", False)
    drift = rb.drift_shift(brief, sp, pred)
    if VAR == "nothermal":
        th = np.zeros(24)
    else:
        try:
            th = thermal_merit.spread_adjustment(brief, sp)
        except Exception:
            th = np.zeros(24)
    rows.append(pd.DataFrame({"delivery_utc": pd.to_datetime(pred["delivery_utc"], utc=True), "day": str(D.date()),
                              "s_v2r": pred["s_hat"].to_numpy(float), "drift": float(drift or 0.0), "thermal": th,
                              "feeds": fp.exists() and VAR != "nofeeds", "extras_used": ext}))
df = pd.concat(rows, ignore_index=True)
df["s_final"] = df.s_v2r + df.drift + df.thermal
df.to_parquet(f"/tmp/r2v_R2V4/shat_{VAR}.parquet")
r2 = df[df.day >= "2025-07-31"].groupby("day").agg(ext=("extras_used", "first"), th=("thermal", lambda x: (x != 0).any()))
print(VAR, "rows", len(df), "R2 days", len(r2), "extras-branch days", int(r2.ext.sum()), "thermal-nonzero days", int(r2.th.sum()), f"{time.time()-t0:.0f}s")
