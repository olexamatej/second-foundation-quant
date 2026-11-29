"""Per-day counterfactual scoreboard for simple gate-known rules on live days, plus competitor tracking.

Read-only: reads runs/live/pnl.jsonl (last row per round), runs/live/leaderboard.jsonl and the history archive.
No API calls. All rules are 20 MW price-taker (always filled), no impact. Spread = realised − DA; a buy earns
+spread·MW, a sell −spread·MW. Gate for day D = D−1 12:00 UTC: spreads of products ending by then are known.

  nice -n 19 .venv/bin/python research/why_live/cf/scoreboard.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from research.lag1.live_replay import live_rounds, live_spreads  # noqa: E402

MW = 20.0
START = "2025-01-20"
FLIP_THR = 20.0
OUT = ROOT / "research" / "why_live" / "cf" / "out"


def all_spreads(rounds: dict) -> pd.DataFrame:
    sp = pd.concat([v1.history_spreads(), live_spreads(rounds)], ignore_index=True)
    return sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)


def known_at_gate(sp: pd.DataFrame, day: str) -> pd.DataFrame:
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    return sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]


def sgn(x: float) -> float:
    return 0.0 if not np.isfinite(x) or x == 0 else float(np.sign(x))


def day_rows(day: str, r: dict, sp: pd.DataFrame) -> list[dict]:
    k = known_at_gate(sp, day)
    d0 = pd.Timestamp(day, tz="UTC")
    dm1 = k[(k.delivery_utc >= d0 - pd.Timedelta(days=1)) & (k.delivery_utc < d0 - pd.Timedelta(hours=12))]
    dm2 = k[(k.delivery_utc >= d0 - pd.Timedelta(days=2)) & (k.delivery_utc < d0 - pd.Timedelta(days=1))]
    am_mean = float(dm1.spread.mean()) if len(dm1) else np.nan
    d2_mean = float(dm2.spread.mean()) if len(dm2) else np.nan
    win = k[k.delivery_utc >= k.delivery_utc.max() - pd.Timedelta(days=60)]
    g = win.groupby(win.delivery_utc.dt.hour)["spread"]
    hm = pd.DataFrame({"mean": g.mean(), "sd": g.std(ddof=1), "n": g.count()})
    hm["t"] = hm["mean"] / (hm["sd"] / np.sqrt(hm["n"]))
    rows = []
    for h in r["hours"]:
        if h.get("realised") is None or h.get("da") is None:
            continue
        hr = int(h["hour"])
        s = h["realised"] - h["da"]
        ours = 1.0 if h["side"] == "buy" else -1.0
        c, d = sgn(am_mean), sgn(d2_mean)
        f = sgn(hm.at[hr, "mean"]) if hr in hm.index else 0.0
        f_t3 = f if hr in hm.index and abs(hm.at[hr, "t"]) >= 3.0 else 0.0
        g_side = c if (np.isfinite(am_mean) and abs(am_mean) > FLIP_THR and c != 0) else ours
        rows.append({
            "day": day, "hour": hr, "delivery_utc": d0 + pd.Timedelta(hours=hr), "spread": s,
            "am_mean": am_mean, "d2_mean": d2_mean, "our_side": ours, "our_mw": h["mw"], "our_filled": h["filled"] or 0.0,
            "a_actual": h["pnl"] or 0.0,
            "b_always_buy": MW * s,
            "c_sign_dm1_am": c * MW * s,
            "d_sign_dm2": d * MW * s,
            "e_our_side_20mw": ours * MW * s,
            "e2_our_mw_allfill": ours * h["mw"] * s,
            "f_hourly_mean60": f * MW * s,
            "f2_v0_t3": f_t3 * MW * s,
            "g_ours_flip_am20": g_side * MW * s,
        })
    return rows


RULES = ["a_actual", "b_always_buy", "c_sign_dm1_am", "d_sign_dm2", "e_our_side_20mw", "e2_our_mw_allfill",
         "f_hourly_mean60", "f2_v0_t3", "g_ours_flip_am20"]
TEAMS = ["Mixstars", "Pastikari", "gex", "aLLMighty aLLMonds", "nahé op(i)ce"]


def leaderboard_periods(hourly: pd.DataFrame) -> pd.DataFrame:
    lb = [json.loads(x) for x in (ROOT / "runs/live/leaderboard.jsonl").read_text().splitlines()]
    snaps = []
    for d in lb:
        row = {"as_of": pd.Timestamp(d["as_of"]), "ours_lb": d["pnl_eur"]}
        row.update({n: p for _, n, p in d["top5"]})
        snaps.append(row)
    s = pd.DataFrame(snaps).sort_values("as_of", ignore_index=True)
    end = hourly.delivery_utc + pd.Timedelta(hours=1)
    out = []
    for i in range(1, len(s)):
        a0, a1 = s.as_of[i - 1], s.as_of[i]
        m = (end > a0) & (end <= a1)
        row = {"from": a0, "to": a1, "ours_lb": s.ours_lb[i] - s.ours_lb[i - 1]}
        for t in TEAMS:
            row[t] = (s.at[i, t] - s.at[i - 1, t]) if t in s and pd.notna(s.at[i, t]) and pd.notna(s.at[i - 1, t]) else np.nan
        for rname in RULES:
            row[rname] = hourly.loc[m, rname].sum()
        row["n_hours"] = int(m.sum())
        out.append(row)
    return pd.DataFrame(out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rounds = live_rounds()
    sp = all_spreads(rounds)
    hourly = pd.DataFrame([x for day, r in rounds.items() if len(r["hours"]) == 24 for x in day_rows(day, r, sp)])
    hourly.to_csv(OUT / "hourly.csv", index=False)
    daily = hourly.groupby("day")[RULES + ["am_mean", "d2_mean"]].agg(
        {**{k: "sum" for k in RULES}, "am_mean": "first", "d2_mean": "first"})
    daily.to_csv(OUT / "daily.csv")
    live = daily[daily.index >= START]
    per = leaderboard_periods(hourly)
    per.to_csv(OUT / "periods.csv", index=False)

    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(f"days {live.index.min()}..{live.index.max()} n={len(live)}")
    tot = pd.DataFrame({"total": live[RULES].sum(), "last10": live[RULES].tail(10).sum(),
                        "mean_day": live[RULES].mean(), "sd_day": live[RULES].std(),
                        "hit_days": (live[RULES] > 0).mean()})
    tot["t"] = tot.mean_day / (tot.sd_day / np.sqrt(len(live)))
    print(tot.round(2))
    print("\nlast 10 days:\n", live[RULES + ["am_mean", "d2_mean"]].tail(10).round(0))
    print("\nper-period (leaderboard diffs vs rule PnL over same delivery hours):")
    print(per.round(0).to_string())
    print("\nours_lb vs a_actual check (max abs diff):", float((per.ours_lb - per.a_actual).abs().max()))
    rows = []
    for t in ["Mixstars", "Pastikari", "gex"]:
        for window, p in (("all", per), ("from 01-19", per[per["from"] >= pd.Timestamp("2025-01-19", tz="UTC")])):
            q = p.dropna(subset=[t])
            if len(q) < 3:
                continue
            rr = {"team": t, "window": window, "n": len(q), "team_sum": q[t].sum()}
            for rname in RULES:
                rr[rname] = np.corrcoef(q[t], q[rname])[0, 1]
            rows.append(rr)
    corr = pd.DataFrame(rows)
    corr.to_csv(OUT / "corr.csv", index=False)
    print("\ncorrelation of competitor per-period PnL with rule per-period PnL:\n", corr.round(2).to_string())
    # Scale fit: team ≈ β·rule (no intercept) for best rules, residual sd
    fits = []
    for t in ["Mixstars", "Pastikari"]:
        q = per.dropna(subset=[t])
        for rname in RULES:
            x, y = q[rname].to_numpy(), q[t].to_numpy()
            beta = float(x @ y / (x @ x)) if x @ x > 0 else np.nan
            fits.append({"team": t, "rule": rname, "beta": beta, "r2_noint": 1 - ((y - beta * x) ** 2).sum() / (y ** 2).sum()})
    print("\nno-intercept fit team ≈ β·rule:\n", pd.DataFrame(fits).round(2).to_string())


if __name__ == "__main__":
    main()
