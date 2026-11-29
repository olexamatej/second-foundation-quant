"""Seed file for bot/strategy_v2rd's D̂ cache from the exact live D̂ we can recover. Read-only on runs/.

Exact D̂ sources: saved live briefs (runs/diag_d, v2r.predict on gate spreads, the live cutoff) and every live hour
whose n=1 order was under the cap (|Ŝ| = 2K·mw, so D̂ = price − sgn·K·mw; v2 and v2r price identically there).
Output rows match strategy_v2rd.persist. Rerun at deploy time to pick up the newest pnl.jsonl rows.

  nice -n 19 .venv/bin/python research/lag1/seed_v2rd_dhat.py [out]   # default research/lag1/out/v2rd_dhat_seed.jsonl
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research" / "lag1")]

from bot import _v1_core as v1  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from live_replay import exact_brief, gate_spreads, live_rounds, live_spreads  # noqa: E402


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "research/lag1/out/v2rd_dhat_seed.jsonl"
    assert "runs/live" not in str(out.resolve()), "write the seed outside runs/live; copy it at deploy"
    rounds = live_rounds()
    all_sp = pd.concat([v1.history_spreads(), live_spreads(rounds)], ignore_index=True)
    all_sp = all_sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    dh: dict[pd.Timestamp, float] = {}
    n_brief = n_cap = 0
    for day, r in rounds.items():
        b = exact_brief(day)
        if b is not None:
            pr = v2r.predict(b, gate_spreads(all_sp, day))
            dh.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["d_hat"].astype(float)))
            n_brief += len(pr)
            continue
        cap = float(r.get("cap_mw") or 20.0)
        for h in r["hours"]:
            if h.get("side") and h.get("mw") and h["mw"] < cap - 1e-3 and h.get("price") is not None:
                sg = 1.0 if h["side"] == "buy" else -1.0
                dh[pd.Timestamp(f"{day} {h['hour']}:00", tz="UTC")] = h["price"] - sg * v2.K_REAL * h["mw"]
                n_cap += 1
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with out.open("w") as f:
        for t in sorted(dh):
            gate = t.floor("D") - pd.Timedelta(hours=12)
            f.write(json.dumps({"delivery_utc": t.isoformat(), "d_hat": dh[t], "gate": gate.isoformat(),
                                "written_utc": now, "source": "seed"}) + "\n")
    last = max(dh)
    recent = sum(t >= last.floor("D") - pd.Timedelta(days=7) for t in dh)
    print(f"{len(dh)} rows ({n_brief} from saved briefs, {n_cap} under-cap hours), last {last}; "
          f"{recent} rows in the 7 days before the last live day -> {out}")


if __name__ == "__main__":
    main()
