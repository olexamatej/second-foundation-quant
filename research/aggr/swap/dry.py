"""Offline dry run of the v2ra swap candidates against v2rs (no API, no writes outside /tmp).

Briefs: runs/live/diag/brief_r0.json as is (day 2025-01-01, empty stores: v2r/v2 path) and the same brief moved to
delivery day DAY (default 2025-04-08, outlook values from r0, timestamps shifted) with spreads = data/history +
runs/live/pnl.jsonl cut at the gate and copies of the live Ŝ / D̂ stores in /tmp (full v2rb path: drift + D̂ bias).
Each book goes through bot.run.clip at 20/60/180 MW and 10 (and 1) orders/side.

  nice -n 19 .venv/bin/python research/aggr/swap/dry.py
"""
import copy
import importlib.util
import json
import os
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "kit")]
for k, src in (("SF_V2RD_DHAT", "v2rd_dhat.jsonl"), ("SF_V2RB_SHAT", "v2rb_shat.jsonl")):
    dst = Path("/tmp/aggr_swap") / src
    dst.parent.mkdir(exist_ok=True)
    shutil.copy(ROOT / "runs/live" / src, dst)  # appends from the dry run land in /tmp, never in runs/live
    os.environ[k] = str(dst)
for k in ("SF_V2RS_OFF", "SF_V2RS_FRAC"):
    os.environ.pop(k, None)

from bot.run import clip, load_history, merge_pnl_log  # noqa: E402

DAY = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else "2025-04-08", tz="UTC")


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SW = ROOT / "research/aggr/swap"
mods = {
    "v2rs": load(ROOT / "runs/rehearsal/strategy_v2rs_swap.py", "c_v2rs"),
    "v2rs_nd": load(ROOT / "runs/rehearsal/strategy_v2rs_no_dhat.py", "c_v2rs_nd"),
    "v2ra": load(SW / "strategy_v2ra_swap.py", "c_v2ra"),
    "v2ra_nd": load(SW / "strategy_v2ra_nd_swap.py", "c_v2ra_nd"),
}
raw = json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())
hist = merge_pnl_log(load_history(ROOT / "data/history"))


def brief(day: pd.Timestamp | None, limit: float, n: int) -> tuple[dict, pd.DataFrame]:
    b = copy.deepcopy(raw)
    sh = (day - pd.Timestamp(b["delivery_day"], tz="UTC")) if day is not None else pd.Timedelta(0)
    mv = lambda x: (pd.Timestamp(x) + sh).to_pydatetime()  # noqa: E731
    b["products"] = [mv(p) for p in b["products"]]
    b["product_ends"] = [mv(p) for p in b["product_ends"]]
    b["simulated_gate_at"] = mv(b["simulated_gate_at"])
    b["delivery_day"] = (pd.Timestamp(b["delivery_day"]) + sh).date()
    for r in b.get("outlook", []):
        for k in ("delivery_start", "delivery_end", "delivery_utc"):
            if k in r:
                r[k] = str(pd.Timestamp(r[k]) + sh)
    b["order_constraints"].update(max_buy_mw_per_product=limit, max_sell_mw_per_product=limit,
                                  max_orders_per_side_per_product=n)
    gate = pd.Timestamp(b["simulated_gate_at"])
    sp = hist[hist["delivery_utc"] + pd.Timedelta(hours=1) <= gate].reset_index(drop=True)
    return b, sp


def run(mod, b, sp):
    t = time.time()
    o = mod.decide(b, sp)
    dt = time.time() - t
    return o, clip(o, b["order_constraints"], set(b["products"])), dt


def checks(raw_o, o, b) -> dict:
    lim = b["order_constraints"]
    per, mw = Counter(), Counter()
    for x in o:
        per[(x.delivery_utc, x.side)] += 1
        mw[(x.delivery_utc, x.side)] += x.volume_mw
    capfloor = sum(x.price_eur_mwh in (lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]) for x in o)
    return {"raw": len(raw_o), "clipped": len(o), "lossless": len(raw_o) == len(o),
            "max_per_side": max(per.values(), default=0), "max_mw": round(max(mw.values(), default=0), 3),
            "mw_ok": max(mw.values(), default=0) <= lim["max_buy_mw_per_product"] + 1e-9,
            "n_ok": max(per.values(), default=0) <= lim["max_orders_per_side_per_product"],
            "cap_floor_px": capfloor, "both_sides": len({p for p, s in per if (p, "buy") in per and (p, "sell") in per})}


def setc(m, off, frac, hours=None):
    m.AGGR_OFFSET, m.AGGR_FRACTION, m.AGGR_HOURS = off, frac, hours


fails = []
for name in ("v2ra", "v2ra_nd"):  # warm via the module, as run.warm_strategy does
    t = time.time()
    print(f"warm {mods[name].warm()} {time.time() - t:.1f}s")

for day, tag in ((None, "r0_2025-01-01"), (DAY, f"live_{DAY.date()}")):
    for L, n in ((20, 10), (60, 10), (180, 10), (180, 1)):
        b, sp = brief(day, L, n)
        base = {k: run(mods[k], b, sp) for k in ("v2rs", "v2rs_nd")}
        for cand, ref in (("v2ra", "v2rs"), ("v2ra_nd", "v2rs_nd")):
            m = mods[cand]
            setc(m, 20.0, 0.5)
            par = run(m, b, sp)
            parity = par[1] == base[ref][1]
            setc(m, 40.0, 1.0)
            ro, o, dt = run(m, b, sp)
            _, o2, dt2 = run(m, b, sp)
            c = checks(ro, o, b)
            H = {6, 7, 8, 17, 18, 19}
            setc(m, 0.0, 0.0)  # OFF = 0: plain v2 ladder (v2rb / no-D̂ v2rb book)
            _, plain, _ = run(m, b, sp)
            setc(m, 40.0, 1.0, H)
            _, oh, _ = run(m, b, sp)
            hr = lambda x: pd.Timestamp(x.delivery_utc).tz_convert("UTC").hour  # noqa: E731
            hours_ok = ([x for x in oh if hr(x) in H] == [x for x in o if hr(x) in H]
                        and [x for x in oh if hr(x) not in H] == [x for x in plain if hr(x) not in H])
            setc(m, 40.0, 1.0)
            row = {"case": tag, "cand": cand, "L": L, "n": n, "parity_20_0.5": parity, **c,
                   "s_cold_or_1st": round(dt, 2), "s_warm": round(dt2, 2), "repeat_same": o == o2,
                   "hours_ok": hours_ok}
            print(json.dumps(row, default=str))
            if not (parity and c["mw_ok"] and c["n_ok"] and c["cap_floor_px"] == 0 and o == o2 and hours_ok):
                fails.append(row)
            if (L, n) == (60, 10) and day is not None:
                diff = pd.DataFrame([(x.delivery_utc, x.side, x.price_eur_mwh, x.volume_mw) for x in base[ref][1]],
                                    columns=["t", "side", "px_ref", "mw_ref"])
                new = pd.DataFrame([(x.price_eur_mwh, x.volume_mw) for x in o], columns=["px_new", "mw_new"])
                g_ref = diff.groupby(["t", "side"]).agg(n_ref=("px_ref", "size"), px_ref_min=("px_ref", "min"),
                                                        px_ref_max=("px_ref", "max"), mw_ref=("mw_ref", "sum"))
                nd = pd.DataFrame([(x.delivery_utc, x.side, x.price_eur_mwh, x.volume_mw) for x in o],
                                  columns=["t", "side", "px", "mw"])
                g_new = nd.groupby(["t", "side"]).agg(n_new=("px", "size"), px_new_min=("px", "min"),
                                                      px_new_max=("px", "max"), mw_new=("mw", "sum"))
                tab = g_ref.join(g_new, how="outer").reset_index()
                tab["t"] = pd.to_datetime(tab["t"], utc=True).dt.strftime("%H")
                out = SW / f"diff_{cand}_vs_{ref}_{DAY.date()}_L60n10.csv"
                tab.round(2).to_csv(out, index=False)
                print(tab.round(1).to_string(index=False))
print("FAILS:", len(fails))
