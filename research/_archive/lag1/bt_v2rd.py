"""Gate backtest of v2, v2r, v2rd (bot/strategy_v2rd.py) and research's v2r_dadj at several MW limits.

Same engine as research/lag1/bt.py (known_spreads(gate), DA-curve clearing, realised self-impact), but the known
spreads carry a `da` column as bot/run.py does after runs/rehearsal/fix_da_run.diff. v2rd keeps its own D̂ cache
from the days it has decided (as live). v2r_dadj = research's bias rule, for cross-checking.

  nice -n 19 .venv/bin/python research/lag1/bt_v2rd.py --start 2023-07-01 --end 2024-04-01 --out research/lag1/out/v2rd_a.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from bot.run import clip  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", default="20,60,180")
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2100-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    import os, tempfile  # noqa: E401
    os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_v2rd_dhat.jsonl")[1]  # never runs/live
    from bot import strategy_v2, strategy_v2r, strategy_v2rd
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    limits = [float(x) for x in a.limits.split(",")]
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0 = [], time.time()
    dhat: dict = {}
    da_of = dict(zip(prices["delivery_utc"], prices["da"]))
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
        known = k[["delivery_utc", "spread", "da"]].reset_index(drop=True)
        by_t = day.set_index("delivery_utc")
        pr = strategy_v2r.predict(bk.make_brief(day, tz, limits[0], -500.0, 4000.0, 1), known)
        if pr is not None:  # research rule (bt.py), unchanged
            dhat.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["d_hat"]))
        past = [(t, v) for t, v in dhat.items() if gate - pd.Timedelta(days=7) <= t and t + pd.Timedelta(hours=1) <= gate]
        rbias = float(np.mean([da_of[t] - v for t, v in past if t in da_of])) if len(past) >= 12 else 0.0
        b, n = strategy_v2rd.bias(known, gate, strategy_v2rd._DHAT)
        variants = {"v2": strategy_v2.decide, "v2r": strategy_v2r.decide, "v2rd": strategy_v2rd.decide}
        if pr is not None:
            variants["v2r_dadj"] = lambda br, kn, pr=pr, rb=rbias: strategy_v2rd.book(br, pr, rb)
        for mw, (name, decide) in [(mw, kv) for mw in limits for kv in variants.items()]:
            brief = bk.make_brief(day, tz, mw, -500.0, 4000.0, 1)
            orders = clip(decide(brief, known), brief["order_constraints"], set(brief["products"]))
            for o in orders:
                t = pd.Timestamp(o.delivery_utc)
                r = by_t.loc[t]
                cv = curves.get(t)
                if cv is None or not np.isfinite(r["realised"]):
                    continue
                base, p, fills = clear_book(*cv, [(o.side, o.price_eur_mwh, o.volume_mw)])
                net = fills[0] * (1 if o.side == "buy" else -1)
                da = r["da"] + (p - base)
                realised = r["realised"] - REALISED_K_IMBALANCE * net
                rows.append({"strategy": name, "day": day_str, "hour": t.hour, "mw": mw, "side": o.side,
                             "vol": o.volume_mw, "filled": fills[0], "net": net, "pnl": net * (realised - da),
                             "spread": r["spread"], "fallback": pr is None, "bias": b, "bias_n": n, "rbias": rbias})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
