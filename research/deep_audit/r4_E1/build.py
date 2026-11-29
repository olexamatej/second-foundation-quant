"""E1 frame: one row per live hour 06-23 UTC, 2025-07-31..2026-10-11, with the base curve (released curve minus our
logged orders), Ŝ, the HB14 anchor d_hb (what the live HB14 ladder prices off), realised price, logged net fill.

Sources
- 2025-07-31..2026-06-28: research/deep_audit/r3_OOS/out/hours_base.pkl (read-only; rebuilt Ŝ, d inferred from the
  passive half of the logged book = D̂ + global 7-d bias). HB14 shift h14 − g7 added from DA − D̂ (runs/live/v2rd_dhat.jsonl),
  wherever D̂ and the 14-d profile exist (none before 2025-11: no logged D̂ there).
- 2026-06-29..2026-10-11: logged Ŝ and anchor from runs/live/shat_final.jsonl (aligned rows); base curve = released curve
  minus ALL our logged orders for that hour. Days before 2026-09-10 get the HB14 shift added; HB14 days already carry it.
Output /tmp/r4_E1/frame.pkl + printed checks."""
import glob, json, pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE / "ref"))
from r8_common import biases  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402

OUT = Path("/tmp/r4_E1"); OUT.mkdir(exist_ok=True)
HB_LIVE = "2026-09-10"; SPLIT = "2026-06-29"; END = "2026-10-11"


def strip(p, S, D, orders):
    S2, D2 = S.copy(), D.copy()
    for side, lim, v in orders:
        if side == "buy":
            D2 = D2 - np.where(p <= lim + 1e-6, v, 0.0)
        else:
            S2 = S2 - np.where(p >= lim - 1e-6, v, 0.0)
    return np.maximum(S2, 0), np.maximum(D2, 0)


# realised + DA from round data
mk, da = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
    for m in json.load(open(f))["market"]:
        t = pd.Timestamp(m["delivery_start"]).tz_convert("UTC")
        if m.get("day_ahead_price_eur_mwh") is not None:
            da[t] = m["day_ahead_price_eur_mwh"]
        if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
            mk[t] = m["settlement_price_eur_mwh"]
dh = {}
for l in open(ROOT / "runs/live/v2rd_dhat.jsonl"):
    try:
        r = json.loads(l); dh[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
    except Exception:
        pass
res = pd.Series({t: da[t] - dh[t] for t in da if t in dh}).sort_index()
L = {}
for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
    for line in open(f):
        r = json.loads(line); L[r["round"]] = r
LD = {}
for r in L.values():
    LD[r["day"]] = r  # last per day
SF = {}
for l in open(ROOT / "runs/live/shat_final.jsonl"):
    r = json.loads(l)
    if r["aligned"]:
        SF[r["day"]] = r

hb = pickle.load(open(ROOT / "research/deep_audit/r3_OOS/out/hours_base.pkl", "rb"))
days_all = sorted({x["day"] for x in hb if x["day"] < SPLIT} | {d for d in SF if SPLIT <= d <= END})
BI = biases(res, days_all)

recs, chk = [], dict(old_ok=0, old_mis=0, new_hours=0, new_skip=0, new_anc_err=[])
for x in hb:
    if x["day"] >= SPLIT or x["hour"] < 6:
        continue
    B = BI[x["day"]]; t = x["t"]; dht = dh.get(t, np.nan)
    ok = np.isfinite(dht) and np.isfinite(B["g7"]) and abs(x["d"] - dht - B["g7"]) < 1.0
    h14 = B["h14"][t.hour]
    sft = (h14 - B["g7"]) if np.isfinite(dht) and np.isfinite(B["g7"]) and np.isfinite(h14) else 0.0  # HB14 depends on the hour profile only
    chk["old_ok" if ok else "old_mis"] += 1
    recs.append(dict(t=t, day=x["day"], hour=x["hour"], p=x["p"], S=x["S"], D=x["D"], s=x["s"], d_hb=x["d"] + sft,
                     hb_sft=sft, hb_amt=sft, real=x["real"], net_act=x["net_act"], src="hb"))

files = {Path(f).stem.split("_")[1]: f for f in glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))}
for day in sorted(SF):
    if not (SPLIT <= day <= END) or day not in files:
        continue
    c = json.load(open(files[day])); lg = L.get(c["days"][0]["source_round_id"])
    if not lg:
        chk["new_skip"] += 1; continue
    sf = SF[day]; prods = [pd.Timestamp(p).tz_convert("UTC") for p in sf["products"]]
    S_ = dict(zip(prods, sf["s_hat"])); D_ = dict(zip(prods, sf["d_hat"]))
    byh = {}
    for h in lg["hours"]:
        byh.setdefault(int(h["hour"]), []).append(h)
    B = BI[day]
    for pr in c["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        if t.hour < 6 or t not in mk or t not in S_:
            continue
        s, d0 = float(S_[t]), float(D_[t])
        if not (np.isfinite(s) and np.isfinite(d0)) or s == 0:
            continue
        rows = byh.get(t.hour, [])
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        p = np.asarray(pr["price_eur_mwh"], float)
        Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
        net_act = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
        h14 = B["h14"][t.hour]
        amt = (h14 - B["g7"]) if np.isfinite(h14) and np.isfinite(B["g7"]) else 0.0  # HB14 shift for this hour
        sft = amt if day < HB_LIVE else 0.0  # HB14-live days already carry it in the logged anchor
        if day < HB_LIVE and t in dh and np.isfinite(B["g7"]):
            chk["new_anc_err"].append(d0 - dh[t] - B["g7"])
        recs.append(dict(t=t, day=day, hour=t.hour, p=p, S=Sb, D=Db, s=s, d_hb=d0 + sft, hb_sft=sft, hb_amt=amt, real=float(mk[t]),
                         net_act=float(net_act), src="log", orders=orders))
        chk["new_hours"] += 1
e = np.abs(np.array(chk.pop("new_anc_err")))
print(chk, "| log-days pre-HB anchor−(D̂+g7) median |err|", np.round(np.median(e), 3) if len(e) else None, "share<1€", (e < 1).mean() if len(e) else None)
R = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D", "orders")} for r in recs])
print("hours", len(R), "days", R.day.nunique(), R.day.min(), R.day.max(), "| mean |HB shift|", R.hb_sft.abs().mean().round(2))
print(R.groupby(R.day.str[:7]).day.nunique().to_dict())
pickle.dump(recs, open(OUT / "frame.pkl", "wb"))
