"""t_jump_size: exact curve re-clear of jump-leg sizing variants vs live 80/40.

Era U (2027-07-01..2027-12-19, live book = rhatu unified convex MM ladder): the jump enters q_target, and the ladder
centre is R_hat + alpha*q_target, so a sizing change = shift EVERY logged order price of product h by
alpha * (leg_cand(h) - leg_80/40(h)). Exact live mechanism (q_target cap clip ignored).
Era M (2026-05-06..2027-06-30, v2rs books, incl. R2 60 MW): logged book + market order (leg_X - leg_hist) for both
base and candidate (h2h2-style, price-taking). R2 legs scaled by cap ratio 1/3.
PnL per hour = q*(rt - k*(q - q_own) - cp), rt = logged DA + spread (realised), q_own = logged net.
  .venv/bin/python -I research/t_jump_size/reclear_jump.py
"""
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
OUT = Path(__file__).parent


def load(p):
    d = pd.read_csv(p)
    t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour})
    o["da"] = d["market.day_ahead_price_eur_mwh"]; o["s"] = d["market.spread_eur_mwh"]
    arr = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in d["forecasts.wind.forecasters_mw"]], float)
    for i in range(4):
        o[f"w{i}"] = arr[:, i]
    return o


d = pd.concat([load("/tmp/sfk/full_r2.csv"), load("/tmp/sfk/full_r3.csv")]).drop_duplicates("t").sort_values("t")
W = [f"w{i}" for i in range(4)]
h0 = d[d.h == 0].set_index("day")[W]; h23 = d[d.h == 23].set_index("day")[W]
prev = (pd.to_datetime(h0.index) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
jp = pd.DataFrame(h0.values - h23.reindex(prev).values, index=h0.index, columns=W)
Z = (jp.mean(axis=1) - 300) / 2300
import os
SHIFT = int(os.environ.get("SF_PLACEBO_SHIFT", "0"))
if SHIFT:  # placebo: circular day shift of z (and agree), sizes then use the wrong day's jump
    Z = pd.Series(np.roll(Z.values, SHIFT), index=Z.index)
AGREE = np.sign(jp).eq(np.sign(jp.mean(axis=1)), axis=0).all(axis=1) & jp.notna().all(axis=1)
if SHIFT:
    AGREE = pd.Series(np.roll(AGREE.values, SHIFT), index=AGREE.index)
RT = (d.da + d.s).set_axis(d.t).to_dict()


def wgt(h):
    return 1.0 if h < 12 else 0.5 if h < 18 else 0.0


def leg(h, z, day_mw, night_mw):  # live shape: night 00-05 = night leg, else day leg * w(h)
    return night_mw * z if h < 6 else day_mw * z * wgt(h)


# pre-registered scaling: match mean |leg| of 80/40 on R2 days only (fixed before any re-clear)
r2days = [x for x in Z.index if x < rc.R180 and np.isfinite(Z[x])]
hrs = range(24)
base_abs = np.mean([abs(leg(h, Z[x], 80, 40)) for x in r2days for h in hrs])
cx_abs = np.mean([abs(leg(h, Z[x] * abs(Z[x]) ** 0.5, 80, 40)) for x in r2days for h in hrs])
ag_abs = np.mean([abs(leg(h, Z[x] * (1.25 if AGREE[x] else 0.85), 80, 40)) for x in r2days for h in hrs])
C_CX, C_AG = base_abs / cx_abs, base_abs / ag_abs
print(f"scales (R2-fitted): convex {C_CX:.3f}, agree {C_AG:.3f}")

CFG = {
    "J80": lambda h, x: leg(h, Z[x], 80, 40),
    "J100": lambda h, x: leg(h, Z[x], 100, 50),
    "J120": lambda h, x: leg(h, Z[x], 120, 60),
    "CONVEX": lambda h, x: C_CX * leg(h, Z[x] * abs(Z[x]) ** 0.5, 80, 40),
    "AGREE": lambda h, x: C_AG * leg(h, Z[x] * (1.25 if AGREE[x] else 0.85), 80, 40),
}

# logged strategy name per day -> era / alpha / historical jump
names = {}
for line in open(ROOT / "runs/live/pnl.jsonl"):
    try:
        r = json.loads(line)
    except Exception:
        continue
    if not r.get("voided_by"):
        names[r["day"]] = r.get("strategy") or ""
books, nets = rc.own_books()


def era_info(day):
    n = names.get(day, "")
    if not n.startswith("v2rs"):
        return None
    m = re.search(r"rhatu([\d.]+)", n)
    alpha = float(m.group(1)) if m else None
    jd = re.search(r"jump(\d+)", n); jn = re.search(r"njump(\d+)", n)
    return alpha, float(jd.group(1)) if jd else 0.0, float(jn.group(1)) if jn else 0.0


def mkt(q):
    return [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]


rows = []
for day, f in sorted(rc.curves().items()):
    info = era_info(day)
    if info is None or day not in books or day not in Z.index or not np.isfinite(Z[day]):
        continue
    alpha, jd_hist, jn_hist = info
    cap = 180.0 if day >= rc.R180 else 60.0
    sc = 1.0 if day >= rc.R180 else 1 / 3
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in RT or not np.isfinite(RT[t]):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float)
        Sb, Db = rc.strip(pp, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float),
                          books[day].get(h, []))
        live = books[day].get(h, [])
        rec = dict(day=day, h=h, rt=RT[t], q_own=nets[day].get(h, 0.0), era="U" if alpha else "M", z=Z[day])
        q0, cp0 = rc.reclear(pp, Sb, Db, live); rec["LOG|q"], rec["LOG|cp"] = q0, cp0
        hist = leg(h, Z[day], jd_hist, jn_hist if jn_hist else 0.0) if h >= 6 or jn_hist else 0.0
        for n, fn in CFG.items():
            if alpha:  # unified ladder: shift prices by alpha * delta leg (base J80 == logged book)
                dc = alpha * (fn(h, day) - CFG["J80"](h, day))
                o = [(s, min(rc.HI, max(rc.LO, p + dc)), v) for s, p, v in live]
            else:
                o = list(live) + mkt(np.clip(sc * (fn(h, day) - hist), -cap, cap))
            rec[n + "|q"], rec[n + "|cp"] = rc.reclear(pp, Sb, Db, o)
        rows.append(rec)

R = pd.DataFrame(rows); R.to_parquet(OUT / (f"reclear_jump_shift{SHIFT}.parquet" if SHIFT else "reclear_jump.parquet"))
print("rows", len(R), "days", R.day.nunique(), "U days", R[R.era == "U"].day.nunique())
u = R[R.era == "U"]
print("sanity U: |LOG q - J80 q| max", float((u["LOG|q"] - u["J80|q"]).abs().max()),
      " median |LOG q - q_own|", float((R["LOG|q"] - R.q_own).abs().median()))
