"""(a) Live feed path audit, offline (no API).

1. History equivalence: for sample 2024 days, rebuild the live feed rows (forecasts for D, every notice revision of events
   overlapping D-1..D+1 — the window bot/run.py:fetch_feeds asks for) and run the exact live path
   (strategy_v2.day_frame -> features.gate_inputs + _v2_core.extras_from_feeds). Compare EXTRA_COLS with gate_frame.
2. Cached live feeds (runs/diag_d, 2025-01-24..26): day_frame with feeds -> extras flag, EXTRA_COLS values, Ŝ_v2 with
   vs without feeds.
3. Failure modes: notices empty, forecasts missing one lead, feeds absent.

  .venv/bin/python research/thermal_feeds/audit_feeds.py
"""
from __future__ import annotations

import json, os, sys, tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SF_V2RD_DHAT", tempfile.mkstemp(suffix="_dhat.jsonl")[1])
os.environ.setdefault("SF_V2RB_SHAT", tempfile.mkstemp(suffix="_shat.jsonl")[1])

from bot import _v2_core as core, strategy_v2 as v2  # noqa: E402
from bot.features import load_category  # noqa: E402

EX = list(core.EXTRA_COLS)


def iso(x):
    return x.isoformat() if hasattr(x, "isoformat") else x


def live_rows(fc, nt, day):
    gate = day - pd.Timedelta(hours=12)
    f = fc[fc["value_date_utc"].dt.floor("D") == day]
    f = f[f["create_date_utc"] <= gate]
    lo, hi = day - pd.Timedelta(days=1), day + pd.Timedelta(days=2)
    ev = nt[(nt["start_utc"] < hi) & (nt["end_utc"] > lo)]["event_id"].unique()
    n = nt[nt["event_id"].isin(ev) & (nt["published_utc"] <= gate)]
    return ([{k: iso(v) for k, v in r.items()} for r in f.to_dict("records")],
            [{k: iso(v) for k, v in r.items()} for r in n.to_dict("records")])


def brief_from_hist(h, day):
    prods = list(pd.date_range(day, periods=24, freq="h"))
    cols = [c for c in h.columns if c.startswith(("solar_forecaster", "wind_forecaster", "load_forecaster"))
            and c.count("_") == 2] + ["solar_installed_mw", "wind_installed_mw", "thermal_announced_mw"]
    o = h.loc[prods, cols].reset_index()
    o["delivery_utc"] = o["delivery_utc"].astype(str)
    return {"products": [str(p) for p in prods], "outlook": o.to_dict("records"),
            "simulated_gate_at": str(day - pd.Timedelta(hours=12)), "delivery_day": str(day.date())}


def main():
    h = core.history_frame()
    arch = core._archive()
    fc, nt = load_category(arch, "forecasts"), load_category(arch, "thermal_notices")
    sp = v2.v1.history_spreads()
    days = pd.date_range("2024-01-03", "2024-12-30", freq="17D", tz="UTC")
    worst = {c: 0.0 for c in EX}
    nonzero = 0
    for day in days:
        f_rows, n_rows = live_rows(fc, nt, day)
        b = brief_from_hist(h, day)
        b["_forecasts"], b["_notices"] = f_rows, n_rows
        d = v2.day_frame(b, sp).set_index("delivery_utc")
        ref = h.loc[d.index]
        for c in EX:
            worst[c] = max(worst[c], float(np.nanmax(np.abs(d[c].to_numpy() - ref[c].to_numpy()))))
        nonzero += int((ref["returning_outage_mw"] > 0).any())
    print("1) history equivalence over", len(days), "days (", nonzero, "with returning_outage>0 ); max |live-path - gate_frame|:")
    for c in EX:
        print(f"   {c:22s} {worst[c]:.6f}")

    print("2) cached live feeds runs/diag_d")
    D = ROOT / "runs" / "diag_d"
    t_end = int(core.training_arrays()["t"].max()) + 1
    for ds in ("2025-01-24", "2025-01-25", "2025-01-26"):
        b = json.loads((D / f"brief_{ds}.json").read_text())
        fcr = json.loads((D / f"forecasts_{ds}.json").read_text())["rows"]
        ntr = {(r["event_id"], r["version"]): r for k in ("Dm1", "D")
               for r in json.loads((D / f"notices_{k}_{ds}.json").read_text())["rows"]}
        b["_forecasts"], b["_notices"] = fcr, list(ntr.values())
        d = v2.day_frame(b, sp)
        ok = all(c in d.columns and d[c].notna().all() for c in EX)
        m1, m0 = core.fitted(t_end, True, v2.LAM), core.fitted(t_end, False, v2.LAM)
        s1, _ = core.predict(m1, d)
        b0 = {k: v for k, v in b.items() if not k.startswith("_")}
        s0, _ = core.predict(m0, v2.day_frame(b0, sp))
        print(f"   {ds}: rows fc={len(fcr)} nt={len(ntr)} extras={ok} "
              + " ".join(f"{c}={d[c].abs().mean():.0f}" for c in EX)
              + f" | Ŝ feeds-nofeeds mean|Δ|={np.mean(np.abs(s1 - s0)):.2f} €/MWh, sign flips {int((np.sign(s1) != np.sign(s0)).sum())}/24")

    print("3) failure modes on 2025-01-24")
    ds = "2025-01-24"
    b = json.loads((D / f"brief_{ds}.json").read_text())
    fcr = json.loads((D / f"forecasts_{ds}.json").read_text())["rows"]
    ntr = json.loads((D / f"notices_D_{ds}.json").read_text())["rows"]
    gate = pd.Timestamp(b["simulated_gate_at"])
    lead9 = [r for r in fcr if abs((gate - pd.Timestamp(r["create_date_utc"])).total_seconds() / 3600 - 9) > 0.5]
    for name, f_, n_ in (("notices=[]", fcr, []), ("l9 run missing", lead9, ntr), ("forecasts=[]", [], ntr)):
        b2 = dict(b, _forecasts=f_, _notices=n_)
        d = v2.day_frame(b2, sp)
        ok = all(c in d.columns and d[c].notna().all() for c in EX)
        vals = " ".join(f"{c}={d[c].abs().mean():.0f}" for c in EX if c in d.columns)
        print(f"   {name:16s} extras={ok} {vals}")


if __name__ == "__main__":
    main()
