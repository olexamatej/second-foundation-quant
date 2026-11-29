"""Local fixed-price live replay (same fill rule as sf_harness live_market.orders_at_market).
Usage: replay.py ARM START STOP  -> /tmp/sfoos/orders_<ARM>.parquet (hourly net MW per delivery hour).
Gate D: brief rebuilt by research/sf60_refit2/livedata (outlook + gate feeds), spreads = archive + live days <= D-2
(what bot/run.merge_live sees). State fresh at START, patched like sf_harness/strategies/wrong_side_fix.py."""
import importlib, sys, time
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
import livedata as ld
ld.RD, ld.FD = Path("/tmp/wsf/cache/rd"), Path("/tmp/wsf/cache/fd")
from bot import _v2rb_core, strategy_v2rd, strategy_v2_adaptive
from bot.run import clip, load_history

ARMS = {"active": "bot.strategy", "v2a_pure_fast": "bot.strategy_v2a_pure_fast", "v2a_fast": "bot.strategy_v2a_fast",
        "v2a_resid": "bot.strategy_v2a_resid", "v2a_nowind": "bot.strategy_v2a_nowind",
        "v2a_soft": "bot.strategy_v2a_soft", "v2a_full": "bot.strategy_v2a_full"}
LIM = {"max_buy_mw_per_product": 60.0, "max_sell_mw_per_product": 60.0, "max_orders_per_side_per_product": 10,
       "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 1200.0}
import os
CAP = float(os.environ.get("CAP", "60")); LIM.update(max_buy_mw_per_product=CAP, max_sell_mw_per_product=CAP, max_orders_per_side_per_product=int(os.environ.get("NORD", "10")))
OUT = Path("/tmp/wsf/out"); TAG = os.environ.get("TAG", "r2")
arm, a, b = sys.argv[1], pd.Timestamp(sys.argv[2], tz="UTC"), pd.Timestamp(sys.argv[3], tz="UTC")
if arm == "fullbook":
    import bot.strategy as _s; _s.NIGHT_OFF_UTC = frozenset(); decide = _s.decide
else:
    decide = importlib.import_module(ARMS[arm]).decide
hist = load_history(ROOT / "data/history")
live = ld.live_spreads()
allsp = pd.concat([hist[hist.delivery_utc < live.delivery_utc.min()], live], ignore_index=True)
_, mk, _ = ld.round_data()
strategy_v2rd._DHAT.clear(); strategy_v2rd._loaded = False; _v2rb_core._live.clear(); strategy_v2_adaptive.reset_state()
empty = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
rows, t0 = [], time.time()
with patch.object(strategy_v2rd, "dhat_file", return_value=None), patch.object(_v2rb_core, "_seed", return_value=empty), \
        patch.object(_v2rb_core, "live_file", return_value=None, create=True):
    for day in pd.date_range(a, b, freq="D"):
        br = ld.brief(day)
        if len(br["outlook"]) != 24 or "_forecasts" not in br:
            print("skip", day.date(), flush=True); continue
        gate = day - pd.Timedelta(hours=12)
        br["simulated_gate_at"] = str(gate); br["order_constraints"] = dict(LIM)
        br["products"] = [pd.Timestamp(p).to_pydatetime() for p in br["products"]]
        sp = allsp[allsp.delivery_utc < day - pd.Timedelta(days=1)].reset_index(drop=True)
        orders = clip(decide(deepcopy(br), sp.copy()), br["order_constraints"], set(br["products"]))
        for p in br["products"]:
            t = pd.Timestamp(p); m = mk.get(t)
            if m is None or not m.get("realised_available"):
                continue
            da, st = m["day_ahead_price_eur_mwh"], m["settlement_price_eur_mwh"]
            q = sum((1 if o.side == "buy" else -1) * o.volume_mw for o in orders if pd.Timestamp(o.delivery_utc) == t
                    and ((o.side == "buy" and o.price_eur_mwh >= da) or (o.side == "sell" and o.price_eur_mwh <= da)))
            rows.append({"t": t, "q": q, "spread": st - da, "pnl": q * (st - da)})
        print(arm, day.date(), round(sum(r["pnl"] for r in rows[-24:])), f"{time.time()-t0:.0f}s", flush=True)
OUT.mkdir(exist_ok=True)
pd.DataFrame(rows).to_parquet(OUT / f"orders_{arm}_{TAG}.parquet")
