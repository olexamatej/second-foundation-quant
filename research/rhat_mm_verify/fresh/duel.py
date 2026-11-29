"""Independent curve re-clear duel over all of R3 (2026-11-23 .. 2027-07-03, 180 MW):
BOOK (8f4436b market orders) vs UNI (1dc4ceb unified MM, alpha 0.55) vs BL_c120_mJ60 (0.5 book 120/60 + 0.5 MM jump 60).

Own code. From research/rhat_mm_verify/reclear.py only `strip` and `reclear` are reused (both are pure curve maths).
Inputs (all read-only, no game API calls):
  data/orders_decode/curves + data/sf_shadow/curves   released DA curves (sf_shadow now to 2027-07-xx)
  /tmp/sf_dh_fresh/briefs.jsonl      gate-known briefs (outlook, gate, constraints) from the VM sqlite snapshot (export_briefs.sh)
  /tmp/sf_r3x/data/{r2_*,r3}.csv     DA, settlement, spread (via /tmp/sf_r3x/data/load.py)
  runs/live/pnl.jsonl (<= 2027-04-04) + /tmp/sf_r3x/fresh/pnl_vm.jsonl (>= 2027-04-05)   our submitted books -> stripped
  /tmp/sf_dh_fresh/h/base.parquet    pre-tilt live S_hat, shape sh, jump z, weight w (harness prep.py, rebuilt privately)
  1dc4ceb:bot/strategy_rhat_mm.py    loaded from git: _arch_model, _build_arch_features, _causal_r_bias, convex_mm_ladder
R_hat = exactly decide_unified's blend: v2.predict (frozen v2) + arch Ridge, each + bot _causal_r_bias, bld/v2/arch fallback,
steady-state caches (every past hour's raw prediction available; no 3-day warm-up). If both biases are None the bot falls
back to the book, so UNI = BOOK there.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
sys.path.insert(0, "/tmp/sf_r3x/data")
from bot import strategy_v2 as v2  # noqa: E402
import load  # noqa: E402

OUT = ROOT / "research/rhat_mm_verify/fresh"
TMP = Path("/tmp/sf_dh_fresh")
R3_START, OLD_END = "2026-11-23", "2027-04-04"  # END = last day with curves and all 24 h settled (set below)


def _load(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


rc = _load("rc_helpers", ROOT / "research/rhat_mm_verify/reclear.py")
src = subprocess.run(["git", "-C", str(ROOT), "show", "1dc4ceb:bot/strategy_rhat_mm.py"],
                     capture_output=True, text=True, check=True).stdout
(TMP / "rmm_1dc4ceb.py").write_text(src)
rmm = _load("rmm_1dc4ceb", TMP / "rmm_1dc4ceb.py")
rmm.ROOT = ROOT
assert rmm.QMAX_MW is None and rmm.M_START == 12.0 and rmm.M_END == 62.0 and rmm.N_TRANCHES == 10

# ---------- market data (settled spreads) ----------
csv = load.load()
csv = csv[csv.y.notna()]
SP = pd.DataFrame({"delivery_utc": csv.t, "spread": csv.y.astype(float), "da": csv.da.astype(float)})
RT = dict(zip(csv.t, csv.da + csv.y))
_full = csv.groupby("day").y.count()
END = min(max(rc.curves()), _full[_full == 24].index.max())
DA = dict(zip(csv.t, csv.da))

# ---------- raw predictions for every brief day (steady-state caches) ----------
briefs = [json.loads(l) for l in open(TMP / "briefs.jsonl")]
V2RAW, ARCH, GATE, LIM = {}, {}, {}, {}
model = rmm._arch_model()
for b in briefs:
    brief = {"products": b["products"], "outlook": b["outlook"], "simulated_gate_at": b["simulated_gate_at"],
             "order_constraints": b["order_constraints"]}
    pred = v2.predict(brief, SP)
    day = v2.day_frame(brief, SP)
    assert pred is not None and day is not None, b["day"]
    ts = [pd.Timestamp(t).tz_convert("UTC") for t in pred.delivery_utc]
    a = rmm._pred_ridge(model, rmm._build_arch_features(day))
    for t, dv, sv, av in zip(ts, pred.d_hat, pred.s_hat, a):
        V2RAW[t], ARCH[t] = float(dv + sv), float(av)
    GATE[b["day"]] = (v2._gate(brief), ts)
    LIM[b["day"]] = b["order_constraints"]


def r_hat_day(day):
    gate, ts = GATE[day]
    hours = np.array([t.hour for t in ts])
    v = np.array([V2RAW[t] for t in ts]); a = np.array([ARCH[t] for t in ts])
    sp = SP[SP.delivery_utc <= gate]
    bv = rmm._causal_r_bias(V2RAW, sp, gate, hours)
    ba = rmm._causal_r_bias(ARCH, sp, gate, hours)
    if bv is not None and ba is not None:
        r, src_ = 0.5 * (v + bv) + 0.5 * (a + ba), "bld"
    elif bv is not None:
        r, src_ = v + bv, "v2"
    elif ba is not None:
        r, src_ = a + ba, "arch"
    else:
        r, src_ = np.full(len(ts), np.nan), "none"
    return dict(zip(ts, r)), src_


# ---------- own books ----------
def own_books():
    books, nets, strat = {}, {}, {}
    for f, lo, hi in ((ROOT / "runs/live/pnl.jsonl", "0", OLD_END), (Path("/tmp/sf_r3x/fresh/pnl_vm.jsonl"), "2027-04-05", "9")):
        for line in open(f):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("voided_by") or not (lo <= r["day"] <= hi):
                continue
            b, n = {}, {}
            for x in r.get("hours") or []:
                h = int(x["hour"])
                b.setdefault(h, []).append((x["side"], float(x["price"]), float(x["mw"])))
                n[h] = n.get(h, 0.0) + (1 if x["side"] == "buy" else -1) * float(x.get("filled") or 0.0)
            books[r["day"]], nets[r["day"]], strat[r["day"]] = b, n, r.get("strategy", "")
    return books, nets, strat


BOOKS, NETS, STRAT = own_books()
CURVES = rc.curves()
B = pd.read_parquet(TMP / "h/base.parquet").set_index("t")


def mkt(q, lim):
    return [] if abs(q) < 0.1 else [("buy", lim["price_cap_eur_mwh"], q)] if q > 0 else [("sell", lim["price_floor_eur_mwh"], -q)]


def scale(o, a):
    return [(sd, p, v * a) for sd, p, v in o if v * a >= 0.1]


def q_book(b, h, cap, dj, nj):
    if h < 6:
        q = nj * b.jz
    else:
        S = b.S if np.isfinite(b.S) else 0.0
        q = 0.025 * S / 0.039 + 2.0 * b.sh + dj * b.jz * b.jw
    return float(np.clip(q, -cap, cap))


rows, srcs, miss = [], {}, {"no_curve": [], "no_book": [], "no_base": 0, "S_nan": 0, "rhat_nan": 0}
for day in pd.date_range(R3_START, END).strftime("%Y-%m-%d"):
    if day not in CURVES:
        miss["no_curve"].append(day); continue
    if day not in BOOKS:
        miss["no_book"].append(day); continue
    RH, srcs[day] = r_hat_day(day)
    lim = LIM[day]; lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
    cap = float(lim["max_buy_mw_per_product"]); assert cap == float(lim["max_sell_mw_per_product"]) == 180.0
    nmax = int(lim["max_orders_per_side_per_product"])
    lad = lambda c: rmm.convex_mm_ladder(c, cap, cap, nmax, lo, hi)
    for pr in json.loads(Path(CURVES[day]).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in B.index:
            miss["no_base"] += 1; continue
        if t not in RT:
            continue
        b = B.loc[t]; miss["S_nan"] += int(h >= 6 and not np.isfinite(b.S))
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = BOOKS[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        q80 = q_book(b, h, cap, 80.0, 40.0)
        q120 = q_book(b, h, cap, 120.0, 60.0)
        rh = RH.get(t, np.nan)
        book = mkt(q80, lim)
        if np.isfinite(rh):
            uni, uni1, mm0 = lad(rh + 0.55 * q80), lad(rh + 1.0 * q80), lad(rh)
            mmj60 = lad(rh + 60.0 * b.jz * rmm.jump_weight(h))
            bl = scale(mkt(q120, lim), .5) + scale(mmj60, .5)
        else:
            miss["rhat_nan"] += 1
            uni = uni1 = mm0 = book                # bot: decide_unified returns None -> book orders
            bl = mmj60 = mkt(q120, lim)             # fallback: book leg only, full size (never hit in R3)
        C = {"OWN": live, "BOOK": book, "UNI": uni, "UNI1.0": uni1, "BL": bl, "BOOK120": mkt(q120, lim), "MMJ60": mmj60, "MM0": mm0}
        r = dict(t=t, day=day, h=h, rt=RT[t], da=DA[t], q_own=NETS[day].get(h, 0.0), q80=q80, rhat=rh,
                 strat=STRAT[day])
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            r[n + "|q"], r[n + "|cp"] = q, cp
        rows.append(r)

R = pd.DataFrame(rows)
R.to_parquet(TMP / "duel_rows.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max(), "hours", len(R))
print("missing:", {k: (v if not isinstance(v, list) else (len(v), v[:5])) for k, v in miss.items()})
print("r_hat source by day:", pd.Series(srcs).value_counts().to_dict())
