"""Parity, fallback, timing and smoke checks for runs/rehearsal/fix_da_run.diff + bot/strategy_v2rd.py. Read-only.

  nice -n 19 .venv/bin/python runs/rehearsal/test_v2rd.py PATCHED_run.py UNPATCHED_run.py [--warm-first]
(UNPATCHED defaults to bot/run.py; pass a pre-patch copy once bot/run.py itself carries the patch.)
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="v2rd_test_"))
os.environ["SF_V2RD_DHAT"] = str(TMP / "dhat.jsonl")  # never runs/live
sys.path[:0] = [str(ROOT / "kit"), str(ROOT), str(ROOT / "research" / "lag1")]

from bot import backtest as bk  # noqa: E402
from bot import strategy_v0, strategy_v1, strategy_v2, strategy_v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402

_append = v2rd.persist
WRITES: set = set()


def _spy(*a, **k):  # record every file v2rd appends to during this test
    WRITES.add(str(v2rd.dhat_file()))
    return _append(*a, **k)


v2rd.persist = _spy

spec = importlib.util.spec_from_file_location("run_patched", sys.argv[1])
run_new = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_new)
args = [a for a in sys.argv[2:] if not a.startswith("--")]
spec = importlib.util.spec_from_file_location("run_unpatched", args[0] if args else ROOT / "bot" / "run.py")
run_old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_old)
assert "da" not in run_old.load_history(Path("/nonexistent")).columns, "UNPATCHED run.py already has da"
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
assert str(v2rd.dhat_file()).startswith(str(TMP)), v2rd.dhat_file()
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

# ---------- persistence: restart keeps the bias; no file -> v2r; corrupt rows; write failure ----------
v2rd._DHAT.clear(); v2rd._loaded = False
f = TMP / "restart.jsonl"
os.environ["SF_V2RD_DHAT"] = str(f)
seq = ["2024-06-10", "2024-06-11", "2024-06-12", "2024-06-13"]
for ds in seq[:3]:
    b_, g_ = hist_day(ds)
    v2rd.decide(b_, at_gate(H_new, g_))
b4, g4 = hist_day(seq[3]); s4 = at_gate(H_new, g4)
before, book_before = v2rd.bias(s4, g4, v2rd._DHAT), v2rd.book(b4, strategy_v2r.predict(b4, s4), v2rd.bias(s4, g4, v2rd._DHAT)[0])
check(f"file written: {len(f.read_text().splitlines())} rows (3 days x 24)", len(f.read_text().splitlines()) == 72)
v2rd._DHAT.clear(); v2rd._loaded = False  # simulated restart
t = time.perf_counter(); n_loaded = v2rd.load(); t_load = time.perf_counter() - t
after = v2rd.bias(s4, g4, v2rd._DHAT)
check(f"restart: bias identical {before} == {after} ({n_loaded} rows loaded in {t_load * 1000:.1f} ms)", before == after)
v2rd._DHAT.clear(); v2rd._loaded = False
check("restart: decide after restart == decide without restart", v2rd.decide(b4, s4) == book_before)
lines = f.read_text().splitlines()
f.write_text("\n".join(lines[:5] + ["{not json", '{"delivery_utc": "x", "d_hat": 1}', '{"d_hat": 3}', lines[5][:20]]
                       + lines[5:]) + "\n")
v2rd._DHAT.clear(); v2rd._loaded = False
check("corrupt/partial rows skipped, bias unchanged", v2rd.load() == len(lines) and v2rd.bias(s4, g4, v2rd._DHAT) == before)
big = TMP / "big.jsonl"  # timing: a whole game's worth of rows (2000 rounds x 24)
big.write_text("".join(lines[i % len(lines)] + "\n" for i in range(48000)))
v2rd._DHAT.clear()
t = time.perf_counter(); v2rd.load(big); print(f"TIME load 48k rows {time.perf_counter() - t:.2f}s")
os.environ["SF_V2RD_DHAT"] = str(TMP / "none.jsonl")
v2rd._DHAT.clear(); v2rd._loaded = False
check("no file -> exactly v2r", v2rd.decide(b4, s4) == strategy_v2r.decide(b4, s4))
os.environ["SF_V2RD_DHAT"] = str(TMP / "no_such_dir" / "x.jsonl")  # append fails
v2rd._DHAT.clear(); v2rd._loaded = False
check("write error -> book unaffected (== v2r on empty cache)", v2rd.decide(b4, s4) == strategy_v2r.decide(b4, s4))
os.environ["SF_V2RD_DHAT"] = str(f)
t = time.perf_counter(); v2rd.decide(b4, s4); print(f"TIME decide incl. append {time.perf_counter() - t:.3f}s")
os.environ["SF_V2RD_DHAT"] = str(TMP / "smoke.jsonl")
check(f"all D̂ appends went to tmp ({len(WRITES)} files)", all(w.startswith(str(TMP)) for w in WRITES))

saved_env = os.environ.pop("SF_V2RD_DHAT")
check("no env + not the live bot -> no file (backtests never touch runs/live)", v2rd.dhat_file() is None)
import __main__  # noqa: E402
real_main = __main__.__file__
__main__.__file__ = str(ROOT / "bot" / "run.py")
check("no env inside bot/run.py -> runs/live/v2rd_dhat.jsonl", v2rd.dhat_file() == ROOT / "runs/live/v2rd_dhat.jsonl")
__main__.__file__ = real_main
os.environ["SF_V2RD_DHAT"] = saved_env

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
check("all D̂ appends went to tmp (end)", all(w.startswith(str(TMP)) for w in WRITES) and len(WRITES) > 0)
print(f"\n{sum(ok)}/{len(ok)} checks passed")
