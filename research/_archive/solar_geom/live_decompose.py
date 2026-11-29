"""Decompose the live PnL from runs/live/pnl.jsonl (copied off the VM) to find where we actually bleed.

Read-only. Breaks the settled rounds down by hour of day, by side, by season of the simulated day and by
regime (early vs recent rounds), and isolates the solar window 09-15 UTC, which is what the geometry solar
forecast changes. Usage: python research/solar_geom/live_decompose.py /tmp/sflive/pnl.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SOLAR_DEPLOY_UTC = pd.Timestamp("2026-11-28T21:27:40+00:00")  # restart that put solar_geometry live


def load(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    rounds, hours = [], []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        sub = pd.Timestamp(r["submitted_utc"])
        rounds.append({"day": r["day"], "submitted": sub, "revision": r["revision"], "pnl": r["pnl_eur"],
                       "traded_mwh": r.get("traded_mwh", np.nan), "hit": r.get("hit_rate", np.nan),
                       "fill": r.get("fill_rate", np.nan), "n_orders": r.get("n_orders", 0),
                       "solar": sub >= SOLAR_DEPLOY_UTC})
        for h in r.get("hours") or []:
            hours.append({"day": r["day"], "submitted": sub, "hour": int(h["hour"]), "side": h["side"],
                          "mw": h["mw"], "filled": h["filled"], "da": h["da"], "realised": h["realised"],
                          "pnl": h["pnl"], "solar": sub >= SOLAR_DEPLOY_UTC})
    rd = pd.DataFrame(rounds).sort_values("submitted").reset_index(drop=True)
    # a re-submitted round (revision 2) supersedes revision 1 of the same day
    rd = rd.drop_duplicates(subset="day", keep="last").reset_index(drop=True)
    hd = pd.DataFrame(hours)
    hd = hd.merge(rd[["day", "submitted"]], on=["day", "submitted"], how="inner")
    hd["date"] = pd.to_datetime(hd["day"])
    hd["month"] = hd["date"].dt.month
    hd["spread"] = hd["realised"] - hd["da"]
    hd["net"] = np.where(hd["side"] == "buy", hd["filled"], -hd["filled"])
    hd["is_mid"] = hd["hour"].between(9, 15)
    hd["season"] = np.where(hd["month"].isin([3, 4, 5, 6]), "Mar-Jun", "other")
    return rd, hd


def block(label: str, d: pd.DataFrame) -> dict:
    traded = d[d["filled"] > 0]
    return {"block": label, "hours": len(d), "filled_h": len(traded),
            "pnl": round(d["pnl"].sum()), "eur_per_filled_h": round(d["pnl"].sum() / max(len(traded), 1), 1),
            "fill": round(d["filled"].sum() / max(d["mw"].sum(), 1e-9), 2),
            "right_side": round(float((np.sign(traded["net"]) == np.sign(traded["spread"])).mean()), 3)
            if len(traded) else np.nan}


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sflive/pnl.jsonl")
    rd, hd = load(path)

    print(f"=== {len(rd)} settled rounds (dedup'd by game day), game days {rd['day'].min()} .. {rd['day'].max()} ===")
    print(f"cumulative PnL {rd['pnl'].sum():,.0f} EUR   mean/round {rd['pnl'].mean():,.0f}   sd {rd['pnl'].std():,.0f}")
    print(f"losing rounds {int((rd['pnl'] < 0).sum())}/{len(rd)}")

    print("\n=== 1. REGIME: PnL per round over the run (chronological thirds and recent windows) ===")
    n = len(rd)
    for lab, sl in [("first third", rd.iloc[: n // 3]), ("middle third", rd.iloc[n // 3: 2 * n // 3]),
                    ("last third", rd.iloc[2 * n // 3:]), ("last 30", rd.tail(30)), ("last 10", rd.tail(10))]:
        print(f"  {lab:14s} n={len(sl):3d}  total {sl['pnl'].sum():>12,.0f}  mean {sl['pnl'].mean():>9,.0f}"
              f"  neg {int((sl['pnl'] < 0).sum()):>3d}  hit {sl['hit'].mean():.2f}  fill {sl['fill'].mean():.2f}")

    print("\n=== 2. WHERE THE MONEY IS: hour of day (all rounds) ===")
    rows = [block(f"{h:02d} UTC", g) for h, g in hd.groupby("hour")]
    hh = pd.DataFrame(rows)
    print(hh.to_string(index=False))

    print("\n=== 3. SOLAR WINDOW vs REST, split by season of the simulated day ===")
    rows = []
    for season, g in hd.groupby("season"):
        for lab, sub in [("09-15 UTC", g[g["is_mid"]]), ("rest", g[~g["is_mid"]])]:
            rows.append(block(f"{season} {lab}", sub))
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== 4. BUY vs SELL ===")
    print(pd.DataFrame([block(f"{s}", g) for s, g in hd.groupby("side")]).to_string(index=False))

    print("\n=== 5. BUY/SELL x solar window ===")
    rows = []
    for s, g in hd.groupby("side"):
        for lab, sub in [("09-15", g[g["is_mid"]]), ("rest", g[~g["is_mid"]])]:
            rows.append(block(f"{s} {lab}", sub))
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== 6. WORST 10 ROUNDS and their hour concentration ===")
    worst = rd.nsmallest(10, "pnl")
    for r in worst.itertuples(index=False):
        g = hd[hd["day"] == r.day]
        mid = g[g["is_mid"]]["pnl"].sum()
        rest = g[~g["is_mid"]]["pnl"].sum()
        top = g.nsmallest(2, "pnl")[["hour", "pnl"]].to_numpy()
        tops = ", ".join(f"{int(h):02d}h {p:,.0f}" for h, p in top)
        print(f"  {r.day}  {r.pnl:>12,.0f}   09-15 {mid:>11,.0f}  rest {rest:>11,.0f}   worst: {tops}")
    print(f"  worst 10 together: {worst['pnl'].sum():,.0f} EUR "
          f"({worst['pnl'].sum() / rd['pnl'].sum() * 100:.0f}% of cumulative)")

    print("\n=== 7. MONTH of the simulated day ===")
    md = hd.groupby("month").apply(lambda g: pd.Series(block(str(g.name), g)), include_groups=False)
    print(md.to_string(index=False))

    print("\n=== 8. SINCE THE SOLAR DEPLOY (tiny n, descriptive only) ===")
    for flag, lab in [(False, "before solar"), (True, "with solar")]:
        sl = rd[rd["solar"] == flag]
        g = hd[hd["solar"] == flag]
        if not len(sl):
            continue
        mid = g[g["is_mid"]]
        print(f"  {lab:14s} rounds {len(sl):3d}  total {sl['pnl'].sum():>12,.0f}  mean {sl['pnl'].mean():>9,.0f}"
              f"   09-15: {mid['pnl'].sum():>11,.0f} over {len(mid[mid['filled'] > 0])} filled h"
              f"  right_side {float((np.sign(mid[mid['filled'] > 0]['net']) == np.sign(mid[mid['filled'] > 0]['spread'])).mean()):.3f}")

    print("\n=== 9. FILL RATE: are we getting filled where it pays? ===")
    tr = hd[hd["filled"] > 0].copy()
    tr["right"] = np.sign(tr["net"]) == np.sign(tr["spread"])
    print(f"  overall right-side rate {tr['right'].mean():.3f} on {len(tr)} filled hours")
    print(f"  mean |spread| when right {tr[tr['right']]['spread'].abs().mean():.1f} "
          f"vs when wrong {tr[~tr['right']]['spread'].abs().mean():.1f} EUR/MWh")
    print("  by quartile of |spread|:")
    tr["q"] = pd.qcut(tr["spread"].abs(), 4, labels=["q1 small", "q2", "q3", "q4 large"])
    print(tr.groupby("q", observed=True).apply(
        lambda g: pd.Series({"hours": len(g), "pnl": round(g["pnl"].sum()), "right": round(g["right"].mean(), 3)}),
        include_groups=False).to_string())

    out = Path(__file__).parent / "live_decompose_rounds.csv"
    rd.to_csv(out, index=False)
    hd.to_csv(Path(__file__).parent / "live_decompose_hours.csv", index=False)
    print(f"\nwrote {out} and live_decompose_hours.csv")


if __name__ == "__main__":
    main()
