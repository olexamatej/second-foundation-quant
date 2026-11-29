"""E3 prep: per live hour (00-23 UTC), 2025-07-31..latest curve, the base curve (released curve minus our logged
orders), Ŝ, the HB14 anchor, realised price and our logged net fill. Output /tmp/r4_E3/hours.pkl (list of dicts).

Ŝ: runs/live/shat_final.jsonl (what live traded, from 2026-06-29) else r3_OOS recompute (s_final, to 2026-08-29).
Anchor d (no HB): logged d in shat_final, else inferred from the logged passive half (sf_r5_nh/prep.anchor).
HB14 anchor: D̂ + hour_bias14 (bot.strategy_v2rd.hour_bias, min 3 pts, else global 7-day bias), used when the
logged anchor matches D̂+g7 or D̂+h14 within 1 € (night/no-book hours: D̂ + bias directly). Else keep d (flag hb=0).
"""
import glob, json, pickle, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/deep_audit/r3_OOS"))
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot.impact import clear  # noqa: E402
from prep import strip, anchor  # noqa: E402

OUT = Path("/tmp/r4_E3"); OUT.mkdir(exist_ok=True)

L = {}
for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
    for line in open(f):
        r = json.loads(line); L[r["round"]] = r
mk, da = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
    for m in json.load(open(f))["market"]:
        t = pd.Timestamp(m["delivery_start"]).tz_convert("UTC")
        if m.get("day_ahead_price_eur_mwh") is not None:
            da[t] = float(m["day_ahead_price_eur_mwh"])
        if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
            mk[t] = float(m["settlement_price_eur_mwh"])
SP = pd.DataFrame({"delivery_utc": list(da), "da": list(da.values())}).sort_values("delivery_utc", ignore_index=True)
DH = {}
for line in open(ROOT / "runs/live/v2rd_dhat.jsonl"):
    r = json.loads(line); DH[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
SF, SFD = {}, {}
for line in open(ROOT / "runs/live/shat_final.jsonl"):
    r = json.loads(line)
    for p, s, d in zip(r["products"], r["s_hat"], r["d_hat"]):
        t = pd.Timestamp(p).tz_convert("UTC"); SF[t] = float(s); SFD[t] = float(d)
RC = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/shat_full.parquet").set_index("delivery_utc").s_final

recs, stat = [], dict(days=0, nolog=0, hb_match=0, hb_nomatch=0, nodhat=0, src_sf=0, src_rc=0)
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
    day = Path(f).stem.split("_")[1]
    if day < "2025-07-31":
        continue
    c = json.load(open(f)); lg = L.get(c["days"][0]["source_round_id"])
    if not lg:
        stat["nolog"] += 1; continue
    stat["days"] += 1
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    g7, n7 = v2rd.bias(SP, gate, DH)
    if n7 < v2rd.MIN_HOURS or not np.isfinite(g7) or abs(g7) > v2rd.MAX_ABS_BIAS:
        g7 = np.nan
    h14 = v2rd.hour_bias(SP, gate, DH, pd.Timedelta(days=14), 3)
    byh = {}
    for h in lg["hours"]:
        byh.setdefault(int(h["hour"]), []).append(h)
    for pr in c["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); hr = t.hour
        if t not in mk:
            continue
        if t in SF:
            s, src = SF[t], "sf"
        elif t in RC.index and np.isfinite(RC[t]):
            s, src = float(RC[t]), "rc"
        else:
            continue
        if not np.isfinite(s) or s == 0:
            continue
        p = np.asarray(pr["price_eur_mwh"], float)
        rows = byh.get(hr, [])
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
        net_act = float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows))
        dh = DH.get(t, np.nan); hb = h14.get(hr, g7)
        if hr >= 6:
            if len(orders) != 10:
                continue  # need a full logged book (as sf_r5_nh/prep)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            if np.sign(s) != sg:
                continue  # rebuilt Ŝ on the other side than live traded: drop (keeps base curve consistent)
            d0 = SFD[t] if t in SFD else anchor(orders) - sg * abs(s)
            ok = np.isfinite(dh) and np.isfinite(g7) and np.isfinite(hb) and (abs(d0 - dh - g7) < 1.0 or abs(d0 - dh - hb) < 1.0)
        else:
            if not (np.isfinite(dh) and np.isfinite(hb)):
                stat["nodhat"] += 1; continue
            d0 = dh + (g7 if np.isfinite(g7) else 0.0); ok = True
        d_hb = dh + hb if ok else d0
        stat["hb_match" if ok else "hb_nomatch"] += 1; stat["src_" + src] += 1
        recs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, s=s, d0=d0, d=d_hb, hb=ok, src=src,
                         real=mk[t], da=da.get(t, np.nan), net_act=net_act, strat=lg.get("strategy", "")))
print(stat, len(recs), recs[0]["day"], recs[-1]["day"])
pickle.dump(recs, open(OUT / "hours.pkl", "wb"))
