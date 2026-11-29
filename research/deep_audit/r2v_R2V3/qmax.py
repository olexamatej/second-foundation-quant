"""R2V3: Qmax size-scaling on R2 re-clear (07-31..04-25), 60 MW curves, Ŝ from sf_r5_nh parquet.
Per hour store (net MW filled n, DA clearing price pb) per book config; PnL for any K_self / crowd gamma is then
  pnl = n * (real - K*(n - net_act) - gamma*Ŝ - pb)      (gamma*Ŝ = extra crowd term, fills held at 60 MW curves)
"""
from __future__ import annotations
import sys, json, pickle
from pathlib import Path
from datetime import date, timedelta
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT / "research/sf_r6_180"))
import check as C  # noqa
from check import rs, clear_book, strip, anchor, LO, HI, CURVES, decode_day, round_data, logs, days_between, net_hat_wf
from bot import strategy_v2 as v2

A, B = "2025-07-31", "2026-04-25"
H13 = "2026-01-26"
CACHE = Path("/tmp/r2v_R2V3/recs.pkl")


def assemble():
    if CACHE.exists():
        return pickle.load(open(CACHE, "rb"))
    days = days_between(A, B)
    fr = round_data([Path("/tmp/sfrefit_nh")])
    L = logs()
    sh = pd.read_parquet(ROOT / "research/sf_r5_nh/out/shat_full.parquet").set_index("delivery_utc").s_final
    recs, crowd_rows = [], []
    for day in [str(date.fromisoformat(days[0]) - timedelta(days=1))] + days:
        cp = CURVES / f"curves_{day}.json"
        if not cp.exists():
            continue
        c = json.load(open(cp))
        lg = L.get(c["days"][0]["source_round_id"])
        ours = np.zeros(24); byh = {}
        if lg:
            for h in lg.get("hours") or []:
                byh.setdefault(int(h["hour"]), []).append(h)
                ours[int(h["hour"])] += float(h.get("filled") or 0) * (1 if h["side"] == "buy" else -1)
        crowd_rows.append(decode_day(c["products"], 60.0, ours).assign(day=day))
        if day not in days or not lg:
            continue
        weak = 13.0 if day >= H13 else 0.0
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); hr = t.hour
            rows = byh.get(hr, [])
            if hr < 6 or t not in fr.index or not np.isfinite(fr.realised_price_eur_mwh.get(t, np.nan)):
                continue
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            s = float(sh.get(t, np.nan))
            if len(orders) != 10 or not np.isfinite(s) or s == 0:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            d = anchor(orders) - sg * abs(s)
            net_act = float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows))
            recs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, d=d, s=s, weak=weak,
                             real=float(fr.realised_price_eur_mwh[t]), net_act=net_act,
                             pnl_log=float(sum(h.get("pnl") or 0 for h in rows))))
    cr = pd.concat(crowd_rows, ignore_index=True)
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")
    net = cr.net
    di = H.index.floor("D")
    H["net"] = net.reindex(H.index).to_numpy()
    H["crowd"] = cr.crowd.reindex(H.index).to_numpy()
    H["net_l1"] = net.reindex(H.index - pd.Timedelta(days=1)).to_numpy()
    H["net_dm1"] = (di - pd.Timedelta(days=1)).map(net.groupby(net.index.floor("D")).mean()).to_numpy()
    sp = fr.spread.dropna(); sp12 = sp[sp.index.hour < 12]
    H["ry12"] = (di - pd.Timedelta(days=1)).map(sp12.groupby(sp12.index.floor("D")).mean()).to_numpy()
    H["nh"] = net_hat_wf(H, 60.0)
    pickle.dump((recs, H), open(CACHE, "wb"))
    return recs, H


def flat_ladder(s, d, cap, n):
    """Same ladder as rs.ladder but q = cap always (flat-at-cap)."""
    if not np.isfinite(s) or s == 0:
        return []
    q = cap
    na = min(n, max(1, round(n * rs.FRAC)))
    off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
    out = rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off)
    if na < n and rs.FRAC < 1:
        out += rs._tranches(s, d, q * (1 - rs.FRAC), n - na, LO, HI, 0.0)
    return out


def fills(recs, s_vec, cap, flat=False):
    n_ = np.zeros(len(recs)); pb_ = np.zeros(len(recs))
    for j, (r, s) in enumerate(zip(recs, s_vec)):
        if not np.isfinite(s) or s == 0:
            continue
        rs.WEAK_S = r["weak"]
        bk = flat_ladder(float(s), r["d"], cap, 10) if flat else rs.ladder(float(s), r["d"], cap, 10, LO, HI)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n_[j] = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))); pb_[j] = pb
    rs.WEAK_S = 13.0
    return n_, pb_


if __name__ == "__main__":
    recs, H = assemble()
    s = H.s.to_numpy()
    F = {}
    for cap in (60, 90, 120, 180):
        for flat in (False, True):
            F[("base", cap, flat)] = fills(recs, s, cap, flat)
            print("done", cap, flat, flush=True)
    sm = lambda T: np.where(np.abs(s) < T, -s, s)
    V = {"V1": sm(6), "V2": sm(13), "V3": np.where(np.abs(s) < 13, 0.0, s),
         "V5x1": s - 0.029 * H.nh.to_numpy(), "V6x1": s - 0.0145 * H.nh.to_numpy(),
         "V5x3": s - 0.029 * 3 * H.nh.to_numpy(), "V6x3": s - 0.0145 * 3 * H.nh.to_numpy()}
    for k, v in V.items():
        for cap in (60, 180):
            F[(k, cap, False)] = fills(recs, v, cap)
        print("done", k, flush=True)
    pickle.dump(F, open("/tmp/r2v_R2V3/fills.pkl", "wb"))
