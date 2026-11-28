"""Parity, fallback, timing and smoke checks for runs/rehearsal/fix_da_run.diff + bot/strategy_v2rd.py. Read-only.

  nice -n 19 .venv/bin/python runs/rehearsal/test_v2rd.py /tmp/v2rd/run.py [--warm-first]
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "kit"), str(ROOT), str(ROOT / "research" / "lag1")]

from bot import backtest as bk  # noqa: E402
from bot import run as run_old  # noqa: E402
from bot import strategy_v0, strategy_v1, strategy_v2, strategy_v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402

spec = importlib.util.spec_from_file_location("run_patched", sys.argv[1])
run_new = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_new)
WARM_FIRST = "--warm-first" in sys.argv
HIST = ROOT / "data" / "history"
DIAG = ROOT / "runs" / "live" / "diag"
ok = []


def check(name, cond):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def at_gate(sp, gate):
    return sp[pd.to_datetime(sp["delivery_utc"], utc=True) + pd.Timedelta(hours=1) <= gate].reset_index(drop=True)


H_old, H_new = run_old.load_history(HIST), run_new.load_history(HIST)
def aware(b):  # the client hands run.py datetimes; the saved JSON has strings
    b["products"] = [pd.Timestamp(p).to_pydatetime() for p in b["products"]]
    return b


brief0 = aware(json.loads((DIAG / "brief_r0.json").read_text()))
gate0 = strategy_v2._gate(brief0)

# ---------- timing (first decide in this process is cold unless --warm-first) ----------
t = time.perf_counter()
if WARM_FIRST:
    v2rd.warm()
    print(f"TIME warm() {time.perf_counter() - t:.2f}s")
t = time.perf_counter()
smoke = v2rd.decide(brief0, at_gate(H_new, gate0))
print(f"TIME first decide ({'after warm' if WARM_FIRST else 'cold'}) {time.perf_counter() - t:.2f}s")
t = time.perf_counter()
v2rd.decide(brief0, at_gate(H_new, gate0))
print(f"TIME second decide {time.perf_counter() - t:.2f}s")
if WARM_FIRST:
    sys.exit(0)

# ---------- run.py parity ----------
check("load_history: identical except added da", H_new.drop(columns="da").equals(H_old))
rd = json.loads((DIAG / "round_data_r0.json").read_text())
PNL = ROOT / "runs" / "live" / "pnl.jsonl"  # read only
P_old, P_new = run_old.merge_pnl_log(H_old, PNL), run_new.merge_pnl_log(H_new, PNL)
check(f"merge_pnl_log: identical except added da ({len(P_new) - len(H_new)} live rows)",
      P_new.drop(columns="da").equals(P_old) and len(P_new) > len(H_new) and P_new["da"].notna().sum() > len(H_new) - 24)
M_old, M_new = run_old.merge_live(P_old, rd), run_new.merge_live(P_new, rd)
check("merge_live: identical except added da", M_new.drop(columns="da").equals(M_old))
live = run_new.merge_live(H_new, rd)
live = live[live["delivery_utc"] >= pd.Timestamp("2025-01-01", tz="UTC")]
check("merge_live: live da == market day_ahead_price", np.allclose(
    live["da"].to_numpy(), [m["day_ahead_price_eur_mwh"] for m in rd["market"] if m["realised_available"]]))
e_old, e_new = run_old.load_history(Path("/nonexistent")), run_new.load_history(Path("/nonexistent"))
check("empty history frame: same plus da", list(e_new.columns) == list(e_old.columns) + ["da"])

STRATS = {"v0": strategy_v0.decide, "v1": strategy_v1.decide, "v2": strategy_v2.decide, "v2r": strategy_v2r.decide}
prices = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY))
days = ["2023-08-14", "2023-11-02", "2024-02-20", "2024-05-09", "2024-08-30", "2024-12-15"]
for ds in days:
    day = prices[prices["delivery_day"].astype(str) == ds]
    brief = bk.make_brief(day, "UTC", 180.0, -500.0, 4000.0, 1)
    g = day["gate_utc"].iloc[0]
    for name, f in STRATS.items():
        a, b = f(brief, at_gate(H_old, g)), f(brief, at_gate(H_new, g))
        check(f"parity {ds} {name} ({len(a)} orders)", a == b and (len(a) > 0 or name == "v0"))
for name, f in STRATS.items():
    for label, (so, sn) in {"history@gate": (at_gate(H_old, gate0), at_gate(H_new, gate0)),
                            "history+pnl_log+round_data": (M_old, M_new)}.items():
        a, b = f(brief0, so), f(brief0, sn)
        check(f"parity brief_r0 {label} {name} ({len(a)} orders)", a == b and (len(a) > 0 or name == "v0"))

# ---------- v2rd fallbacks ----------
def hist_day(ds):
    day = prices[prices["delivery_day"].astype(str) == ds]
    return bk.make_brief(day, "UTC", 180.0, -500.0, 4000.0, 1), day["gate_utc"].iloc[0]


v2rd._DHAT.clear()
b1, g1 = hist_day("2024-06-10")
check("no da column -> exactly v2r", v2rd.decide(b1, at_gate(H_old, g1)) == strategy_v2r.decide(b1, at_gate(H_old, g1)))
v2rd._DHAT.clear()
check("da but empty cache -> exactly v2r", v2rd.decide(b1, at_gate(H_new, g1)) == strategy_v2r.decide(b1, at_gate(H_new, g1)))
b2, g2 = hist_day("2024-06-11")
s2 = at_gate(H_new, g2)
bias, n = v2rd.bias(s2, g2, v2rd._DHAT)
pred2 = strategy_v2r.predict(b2, s2)
p1 = strategy_v2r.predict(b1, at_gate(H_new, g1))
man = s2.set_index("delivery_utc")["da"].reindex(pd.to_datetime(p1["delivery_utc"]).iloc[:12]).to_numpy() - p1["d_hat"].iloc[:12].to_numpy()
check(f"bias after one day uses D−1 00–11 only: n={n}, bias={bias:.2f} == manual {man.mean():.2f}",
      n == 12 and np.isclose(bias, man.mean()))
fut = pd.concat([s2, pd.DataFrame({"delivery_utc": pd.date_range(g2, periods=36, freq="h"),
                                   "spread": 999.0, "da": 9999.0})], ignore_index=True)
for t_, v_ in zip(pd.date_range(g2, periods=36, freq="h"), np.zeros(36)):
    v2rd._DHAT.setdefault(t_, v_)
check("post-gate rows (even with cached D̂) do not move bias", v2rd.bias(fut, g2, v2rd._DHAT) == (bias, n))
for t_ in pd.date_range(g2, periods=36, freq="h"):
    if t_ not in set(pd.to_datetime(p1["delivery_utc"])):
        v2rd._DHAT.pop(t_, None)
got = v2rd.decide(b2, s2)
check("bias active -> v2r book priced at D̂ + bias", got == v2rd.book(b2, pred2, bias) and got != strategy_v2r.decide(b2, s2))
check("book(shift=0) == v2r.decide", v2rd.book(b2, pred2, 0.0) == strategy_v2r.decide(b2, s2))
v2rd.MIN_HOURS = 13
check("fewer than MIN_HOURS -> exactly v2r", v2rd.decide(b2, s2) == strategy_v2r.decide(b2, s2))
v2rd.MIN_HOURS = 12
saved = dict(v2rd._DHAT)
v2rd._DHAT.update({k: v - 500.0 for k, v in saved.items()})
check("|bias| > MAX_ABS_BIAS -> exactly v2r", v2rd.decide(b2, s2) == strategy_v2r.decide(b2, s2))
v2rd._DHAT.clear(); v2rd._DHAT.update(saved)
nomorning = s2[pd.to_datetime(s2["delivery_utc"]) < g2 - pd.Timedelta(hours=12)]
check("D−1 morning missing (v2r -> v2) -> exactly v2", v2rd.decide(b2, nomorning) == strategy_v2.decide(b2, nomorning))
orig = strategy_v2r.predict
strategy_v2r.predict = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
check("exception -> exactly v2", v2rd.decide(b2, s2) == strategy_v2.decide(b2, s2))
strategy_v2r.predict = orig

# ---------- smoke: brief_r0 and the saved live chain 01-24 -> 01-25 -> 01-26 ----------
lim = brief0["order_constraints"]
cl = run_new.clip(smoke, lim, set(brief0["products"]))
check(f"smoke brief_r0: {len(cl)} orders after clip, == v2r (empty cache)",
      len(cl) == 24 and smoke == strategy_v2r.decide(brief0, at_gate(H_new, gate0)))
from live_replay import exact_brief, live_rounds  # noqa: E402
rounds = live_rounds()
rows = [(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"], h["da"])
        for d, r in rounds.items() for h in r["hours"] if h.get("realised") is not None and h.get("da") is not None]
L = pd.DataFrame(rows, columns=["delivery_utc", "spread", "da"])
ALL = pd.concat([H_new, L], ignore_index=True).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
v2rd._DHAT.clear()
for ds in ("2025-01-24", "2025-01-25", "2025-01-26"):
    b = aware(exact_brief(ds))
    g = strategy_v2._gate(b)
    sp = at_gate(ALL, g)
    bb, nn = v2rd.bias(sp, g, v2rd._DHAT)
    o = run_new.clip(v2rd.decide(b, sp), b["order_constraints"], set(b["products"]))
    r = run_new.clip(strategy_v2r.decide(b, sp), b["order_constraints"], set(b["products"]))
    sells = [x for x in o if x.side == "sell"]
    print(f"SMOKE {ds}: bias {bb:+.1f} over {nn} h; {len(o)} orders, {len(sells)} sells; "
          f"mean sell limit v2rd {np.mean([x.price_eur_mwh for x in sells]) if sells else float('nan'):.1f} vs v2r "
          f"{np.mean([x.price_eur_mwh for x in r if x.side == 'sell']) if sells else float('nan'):.1f}; "
          f"live DA mean {np.mean([h['da'] for h in rounds[ds]['hours']]):.1f}")
print(f"\n{sum(ok)}/{len(ok)} checks passed")
