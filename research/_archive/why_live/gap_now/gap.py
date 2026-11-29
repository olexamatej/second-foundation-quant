"""Gap vs Pastikari / Mixstars per leaderboard period, rule proxies, and where we lose. Read-only, no API.

  nice -n 19 .venv/bin/python research/why_live/gap_now/gap.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "why_live" / "cf"))

import scoreboard as sb  # noqa: E402

OUT = ROOT / "research" / "why_live" / "gap_now" / "out"
RECENT = pd.Timestamp("2025-02-18 12:00", tz="UTC")
TEAMS = ["Pastikari", "Mixstars"]


def strat(utc: str) -> str:
    t = utc[11:16]
    return "v2" if t < "20:21" else "v2r" if t < "20:31" else "v2rd" if t < "20:35" else "v2rb"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rounds = sb.live_rounds()
    sp = sb.all_spreads(rounds)
    hourly = pd.DataFrame([x for day, r in rounds.items() if len(r["hours"]) == 24 for x in sb.day_rows(day, r, sp)])
    hourly["strategy"] = hourly.day.map({d: strat(r["submitted_utc"]) for d, r in rounds.items()})
    hourly["blend_e_c"] = 0.5 * hourly.e_our_side_20mw + 0.5 * hourly.c_sign_dm1_am
    hourly["blend_a_c"] = 0.5 * hourly.a_actual + 0.5 * hourly.c_sign_dm1_am
    hourly["always_sell"] = -hourly.b_always_buy
    rules = sb.RULES + ["blend_e_c", "blend_a_c", "always_sell"]
    sb.RULES[:] = rules
    sb.TEAMS[:] = TEAMS
    per = sb.leaderboard_periods(hourly)
    per["ours"] = per.ours_lb
    for t in TEAMS:
        per[f"gap_{t}"] = per[t] - per.ours
    per["strats"] = [",".join(sorted(hourly.loc[(hourly.delivery_utc + pd.Timedelta(hours=1) > a) &
                                                (hourly.delivery_utc + pd.Timedelta(hours=1) <= b), "strategy"].unique()))
                     for a, b in zip(per["from"], per["to"])]
    per.to_csv(OUT / "periods.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 40)
    rec = per[per["from"] >= RECENT]
    print("(1) per period, recent:")
    print(rec[["from", "to", "n_hours", "strats", "ours", "a_actual", *TEAMS, "gap_Pastikari", "gap_Mixstars"]].round(0).to_string())
    print("sum recent:", rec[["ours", *TEAMS]].sum().round(0).to_dict(), "n_days≈", (rec.to - rec["from"]).sum())

    # (2) rule fit per team, early vs recent
    fits = []
    for t in TEAMS:
        for w, p in (("01-19..02-18", per[(per["from"] >= pd.Timestamp("2025-01-19", tz="UTC")) & (per["from"] < RECENT)]),
                     ("02-18..", rec), ("03-02..", per[per["from"] >= pd.Timestamp("2025-03-02", tz="UTC")])):
            q = p.dropna(subset=[t])
            for r in rules:
                x, y = q[r].to_numpy(float), q[t].to_numpy(float)
                beta = float(x @ y / (x @ x)) if x @ x > 0 else np.nan
                fits.append({"team": t, "window": w, "n": len(q), "rule": r,
                             "corr": np.corrcoef(x, y)[0, 1] if len(q) > 2 else np.nan, "beta": beta,
                             "rmse_b1": float(np.sqrt(((y - x) ** 2).mean())), "sum_team": y.sum(), "sum_rule": x.sum()})
    fits = pd.DataFrame(fits)
    fits.to_csv(OUT / "fits.csv", index=False)
    print("\n(2) rule fits (rmse with beta=1):")
    for (t, w), g in fits.groupby(["team", "window"], sort=False):
        print(t, w, "n=", g.n.iloc[0], "team sum", round(g.sum_team.iloc[0]))
        print(g.sort_values("rmse_b1")[["rule", "corr", "beta", "rmse_b1", "sum_rule"]].head(6).round(2).to_string(index=False))

    # (3) where we lose: recent hours, vs proxy rules (our side all filled, flip, sign am)
    h = hourly[hourly.delivery_utc + pd.Timedelta(hours=1) > RECENT].copy()
    h["filled_any"] = h.our_filled > 0
    h["side"] = np.where(h.our_side > 0, "buy", "sell")
    h["regime"] = pd.cut(h.am_mean, [-1e9, -20, 0, 20, 1e9], labels=["am<-20", "-20..0", "0..20", "am>20"])
    h["day_mean_spread"] = h.groupby("day").spread.transform("mean")
    h["day_regime"] = pd.cut(h.day_mean_spread, [-1e9, -20, 0, 20, 1e9], labels=["D<-20", "-20..0", "0..20", "D>20"])
    h["hb"] = (h.hour // 4) * 4
    h["fill_cost"] = h.e2_our_mw_allfill - h.a_actual
    h["vs_flip"] = h.g_ours_flip_am20 - h.a_actual
    h["vs_c"] = h.c_sign_dm1_am - h.a_actual
    h["vs_oracle_side"] = 20 * h.spread.abs() - h.a_actual
    h.to_csv(OUT / "hourly_recent.csv", index=False)
    cols = ["a_actual", "e2_our_mw_allfill", "fill_cost", "c_sign_dm1_am", "g_ours_flip_am20", "blend_e_c", "b_always_buy"]
    nd = h.day.nunique()
    print(f"\n(3) recent hours n={len(h)} days={nd}; EUR/day (sum/{nd}):")
    for k in ["hb", "side", "filled_any", "regime", "day_regime", "strategy"]:
        g = h.groupby(k, observed=True)[cols].sum() / nd
        g["n_h"] = h.groupby(k, observed=True).size()
        print(f"-- by {k}\n", g.round(0).to_string())
    d = h.groupby("day").agg(strategy=("strategy", "first"), am=("am_mean", "first"), dmean=("spread", "mean"),
                             buys=("our_side", lambda s: int((s > 0).sum())), fill=("filled_any", "mean"),
                             **{c: (c, "sum") for c in cols})
    d.to_csv(OUT / "daily_recent.csv")
    print("\nper day recent:\n", d.round(1).to_string())
    # unfilled hours: were they right side?
    u = h[~h.filled_any]
    print("\nunfilled hours: n", len(u), "our-side sign right frac", round(float((u.our_side * u.spread > 0).mean()), 2),
          "missed EUR/day", round(u.e2_our_mw_allfill.sum() / nd), "| filled hours right frac",
          round(float((h[h.filled_any].our_side * h[h.filled_any].spread > 0).mean()), 2))


if __name__ == "__main__":
    main()
