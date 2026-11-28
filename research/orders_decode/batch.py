"""Attribute every fetched day and summarise per team and phase.

uv run python -I research/orders_decode/batch.py [--from D] [--to D] [--jobs N]
Writes data/orders_decode/batch.json (one row per team x day), prints a per-team table.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decode as D  # noqa: E402
from fetch import curves_path  # noqa: E402

OUT = D.ROOT / "data" / "orders_decode" / "batch.json"


def one(day: str) -> list[dict]:
    dd = D.decode_day(day)
    cap = dd["cap"]
    full = cap * np.abs(dd["spread"]).sum()
    rows = []
    for r in dd["res"]:
        q = r["q"]
        row = dict(day=day, cap=cap, team=r["team"], is_us=r["is_us"], pnl=r["pnl"], status=r["status"],
                   pnl_frac=r["pnl"] / full if full else np.nan)
        if q is not None:
            qq = np.nan_to_num(q)
            row.update(net=float(qq.sum()), buy_h=int((qq > 1e-9).sum()), sell_h=int((qq < -1e-9).sum()),
                       full_h=int((np.abs(np.abs(qq) - cap) < 1e-6).sum()),
                       s20_h=int((np.abs(np.abs(qq) - 20) < 1e-6).sum()) if cap != 20 else 0,
                       q=[None if x != x else float(x) for x in q])
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d0", default="2025-07-01")
    ap.add_argument("--to", dest="d1", default="9999")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    days = sorted(p.name[6:16] for p in (D.ROOT / "data" / "orders_decode" / "teams").glob("teams_*.json"))
    days = [d for d in days if a.d0 <= d <= a.d1 and curves_path(d)]
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = [r for rs in ex.map(one, days) for r in rs]
    OUT.write_text(json.dumps(rows))
    df = pd.DataFrame(rows)
    df["ok"] = df.status.isin(["cap", "s20", "exact"])
    g = df.groupby(["cap", "team"]).agg(days=("day", "size"), unique=("ok", "mean"), pnl_frac=("pnl_frac", "mean"),
                                         net=("net", "mean"), full_h=("full_h", "mean"), s20_h=("s20_h", "mean"))
    print(f"{len(days)} days {days[0]}..{days[-1]}")
    print(df.groupby("cap").status.value_counts().unstack(fill_value=0).to_string())
    print(g.round(2).to_string())


if __name__ == "__main__":
    main()
