"""R2V2 stage 1: per R2 hour (all 24 h, 2025-07-31..2026-04-25), re-clear three books on the base curve
(released curve minus our logged orders): Ŝ at cap, Ŝ at cap/2, −Ŝ at cap; caps 60 and 180. Stores net fill and
clearing price so any K can be applied later. Ŝ = s_final (sf_r5_nh/out/shat_full.parquet).
d (ladder anchor) = logged anchor − sgn|Ŝ| when the hour has a logged 10-order book (as sf_r6_180/check.py),
else D̂ (runs/live/v2rd_dhat.jsonl) + that day's median (d_anchor − D̂) (0 if the day has no logged hour).
WEAK_S = 13 (H13) everywhere: the baseline is the current live book.
Run: .venv/bin/python -I research/deep_audit/r2v_R2V2/build.py
"""
import glob, json, pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r5_nh"))
from bot import strategy_v2rs as rs
from bot._v2_backtest import clear_book
from prep import anchor, strip

LO, HI = -500.0, 4000.0
rs.WEAK_S = 13.0
sh = pd.read_parquet(ROOT / "research/sf_r5_nh/out/shat_full.parquet").set_index("delivery_utc")
mk, OL = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
    r = json.load(open(f))
    for m in r["market"]:
        if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
            mk[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = (m["settlement_price_eur_mwh"], m["day_ahead_price_eur_mwh"])
    for o in r["outlook"]:
        OL[pd.Timestamp(o["delivery_start"]).tz_convert("UTC")] = o
dh = {}
for l in open(ROOT / "runs/live/v2rd_dhat.jsonl"):
    try:
        r = json.loads(l); dh[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
    except Exception:
        pass
L = {}
for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
    for l in open(f):
        r = json.loads(l); L[r["round"]] = r

def book(s, d, cap):
    return rs.ladder(float(s), float(d), cap, 10, LO, HI) if s != 0 else []

def clr(p, S, D, bk):
    if not bk:
        return 0.0, np.nan
    _, pb, fb = clear_book(p, S, D, bk)
    return float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))), float(pb)

recs = []
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
    day = Path(f).stem.split("_")[1]
    if not ("2025-07-31" <= day <= "2026-04-25"):
        continue
    c = json.load(open(f))
    lg = L.get(c["days"][0]["source_round_id"])
    byh = {}
    if lg:
        for h in lg.get("hours") or []:
            byh.setdefault(int(h["hour"]), []).append(h)
    # per-hour anchor-derived d where possible
    dd, offs = {}, []
    for hr, rows in byh.items():
        t = pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=hr)
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        if len(orders) == 10 and t in sh.index and sh.s_final[t] != 0:
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            dd[hr] = anchor(orders) - sg * abs(sh.s_final[t])
            if t in dh:
                offs.append(dd[hr] - dh[t])
    b_day = float(np.median(offs)) if offs else 0.0
    for pr in c["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); hr = t.hour
        if t not in mk or t not in sh.index:
            continue
        s = float(sh.s_final[t])
        d = dd.get(hr, dh.get(t, np.nan) + b_day)
        if not np.isfinite(s) or not np.isfinite(d):
            continue
        rows = byh.get(hr, [])
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        p = np.asarray(pr["price_eur_mwh"], float)
        S, D = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
        net_act = float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows))
        rec = dict(t=t, day=day, hour=hr, s=s, d=d, d_src="anchor" if hr in dd else "dhat", real=mk[t][0], da=mk[t][1],
                   net_act=net_act, pnl_log=float(sum(h.get("pnl") or 0 for h in rows)), has_log=bool(lg),
                   s_v2=float(sh.s_v2[t]), s_v2r=float(sh.s_v2r[t]), drift=float(sh.drift[t]))
        o = OL.get(t, {})
        rec["wind_fc"] = np.nanmean([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]) if o else np.nan
        rec["wind_sd"] = np.nanstd([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]) if o else np.nan
        rec["load_fc"] = np.nanmean([o.get(f"load_forecaster_{i}", np.nan) for i in range(1, 5)]) if o else np.nan
        rec["solar_fc"] = np.nanmean([o.get(f"solar_forecaster_{i}", np.nan) for i in range(1, 5)]) if o else np.nan
        rec["wind_inst"] = o.get("wind_installed_mw", np.nan) if o else np.nan
        for cap in (60.0, 180.0):
            for tag, sv, cv in (("f", s, cap), ("h", s, cap / 2), ("x", -s, cap)):
                n, pb = clr(p, S, D, book(sv, d, cv))
                rec[f"n_{tag}{int(cap)}"], rec[f"p_{tag}{int(cap)}"] = n, pb
        recs.append(rec)
H = pd.DataFrame(recs).set_index("t")
H.to_pickle("/tmp/r2v_R2V2/hours.pkl")
print(len(H), H.day.nunique(), H.d_src.value_counts().to_dict())
# feature frame for ex-ante wind-day thresholds (pre-R2 calibration 2025-01..07-30)
F = pd.DataFrame([dict(t=t, wind_fc=np.nanmean([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]),
                       wind_sd=np.nanstd([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]),
                       load_fc=np.nanmean([o.get(f"load_forecaster_{i}", np.nan) for i in range(1, 5)]),
                       solar_fc=np.nanmean([o.get(f"solar_forecaster_{i}", np.nan) for i in range(1, 5)]))
                  for t, o in OL.items()]).set_index("t").sort_index()
F.to_pickle("/tmp/r2v_R2V2/outlook.pkl")
sh.to_pickle("/tmp/r2v_R2V2/shat.pkl")
