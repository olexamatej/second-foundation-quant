"""dayside_leaders step C: live test of the day-level tilt Ŝ' = Ŝ + c·L̂_D (walk-forward predicted leader side).
(1) Re-clear (sf_r8_dd/d.py method): released curves minus our logged orders, rebuilt v2rs+H13 book from logged Ŝ/D̂,
    realised' = realised − K·(net_book − net_logged). Curves: data/orders_decode/curves + data/sf_shadow/curves.
(2) Proxy on all live days with Ŝ and L̂: q = clip(Ŝ'/2K0, ±cap), pnl = q·(spread − K·q).
Writes data/dayside_leaders/live_reclear.csv, live_proxy.csv. Run: nice .venv/bin/python -I research/dayside_leaders/c_live.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/dayside_leaders"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing")); sys.path.insert(0, str(ROOT / "research/crowd180"))
sys.path.insert(0, str(ROOT / "research/sf_re_re6"))
from bot._v2_backtest import clear_book  # noqa: E402
from bt import v2rs  # noqa: E402
from evaluate import K0  # noqa: E402
from reclear import strip  # noqa: E402

KS = (0.0087, 0.0195, 0.028)
CS = (10.0, 20.0, 40.0)


def lastval(path, key):
    d = {}
    for line in open(path):
        r = json.loads(line)
        d[pd.Timestamp(r["delivery_utc"])] = r[key]
    return d


def book(s, d, cap):
    if not np.isfinite(s):
        return []
    return v2rs(s, d, cap, 10, -500.0, 4000.0, off=10.0 if abs(s) < 13 else 20.0)


def variants(s, day, sig):
    v = {"base": s}
    for c in CS:
        v[f"c{c:g}"] = s + c * sig["Lhat"].get(day, 0.0)
    v["yfree20"] = s + 20.0 * sig["yz"].get(day, 0.0)
    return v


def main():
    pr = pd.read_parquet(DATA / "pred_live.parquet")
    sdL = pr.Lhat.std()
    pr["yz"] = pr.yhat / pr.yhat.std() * sdL  # leader-free ŷ rescaled to L̂ units (scale only; descriptive)
    sig = {c: {k.strftime("%Y-%m-%d"): float(v) for k, v in pr[c].items() if np.isfinite(v)} for c in ("Lhat", "yz")}
    cap_day = {k.strftime("%Y-%m-%d"): v for k, v in pr.cap.items()}
    SH = lastval(ROOT / "runs/live/v2rb_shat.jsonl", "s_hat")
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet").dropna(subset=["logged_v2r"])
    for t, v in zip(pd.to_datetime(sf.delivery_utc, utc=True), sf.logged_v2r):
        SH.setdefault(t, float(v))
    DH = lastval(ROOT / "runs/live/v2rd_dhat.jsonl", "d_hat")
    logs = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        logs[r["round"]] = r
    files = {}
    for dd in ("data/orders_decode/curves", "data/sf_shadow/curves"):
        for f in sorted(glob.glob(str(ROOT / dd / "curves_*.json"))):
            files[Path(f).name] = f  # sf_shadow wins on overlap (same release)
    R, nchk, nbad = [], 0, 0
    for name in sorted(files):
        c = json.load(open(files[name]))
        if not c.get("products"):
            continue
        day = c["days"][0]["delivery_day"]
        lg = logs.get(c["days"][0]["source_round_id"])
        if lg is None or cap_day.get(day) != 60 or day not in sig["Lhat"]:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        for p_ in c["products"]:
            t = pd.Timestamp(p_["delivery_start"]).tz_convert("UTC")
            rows = byh.get(t.hour, [])
            s, dh = SH.get(t), DH.get(t)
            if not rows or s is None or dh is None:
                continue
            p = np.asarray(p_["price_eur_mwh"], float)
            S = np.asarray(p_["cumulative_supply_mw"], float)
            D = np.asarray(p_["cumulative_demand_mw"], float)
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            Sb, Db = strip(p, S, D, orders)
            _, pa, fa = clear_book(p, Sb, Db, orders)
            nchk += 1
            nbad += abs(pa - rows[0]["da"]) > 0.01
            real = rows[0]["realised"]
            net_act = sum((f_ if o[0] == "buy" else -f_) for o, f_ in zip(orders, fa))
            rec = dict(day=day, hour=t.hour)
            for vn, sv in variants(s, day, sig).items():
                bk = book(sv, dh, 60.0)
                if bk:
                    _, pb, fb = clear_book(p, Sb, Db, bk)
                    net = sum((f_ if o[0] == "buy" else -f_) for o, f_ in zip(bk, fb))
                else:
                    pb, net = pa, 0.0
                for kr in KS:
                    rec[f"{vn}|{kr}"] = net * (real - kr * (net - net_act) - pb)
            R.append(rec)
    R = pd.DataFrame(R)
    R.to_csv(DATA / "live_reclear.csv", index=False)
    print(f"re-clear: {R.day.nunique()} days {R.day.min()}..{R.day.max()}, {len(R)} h; logged-book DA mismatch >1ct {nbad}/{nchk}")
    sp = {}
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            if h.get("spread_eur_mwh") is not None and h.get("realised_price_eur_mwh") is not None:
                sp[pd.Timestamp(h["delivery_utc"])] = h["spread_eur_mwh"]
    Pr = []
    for t, s in SH.items():
        day = t.strftime("%Y-%m-%d")
        if day not in sig["Lhat"] or t not in sp or s is None or not np.isfinite(s):
            continue
        rec = dict(day=day, hour=t.hour, cap=cap_day.get(day))
        for vn, sv in variants(s, day, sig).items():
            q = float(np.clip(sv / (2 * K0), -rec["cap"], rec["cap"]))
            for kr in KS:
                rec[f"{vn}|{kr}"] = q * (sp[t] - kr * q)
        Pr.append(rec)
    Pr = pd.DataFrame(Pr)
    Pr.to_csv(DATA / "live_proxy.csv", index=False)
    print(f"proxy: {Pr.day.nunique()} days")


if __name__ == "__main__":
    main()
