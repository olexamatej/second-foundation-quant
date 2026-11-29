"""Sep–Oct leader comparison from dashboard /api/teams/day (GET-only data in data/sf_leaders_q4/td_<day>.json).

No orders decode for these days (no curves/key here). Side proxy = implied_avg_mw (pnl / Σspread, dashboard).
Gate-legal features per day D (known at D−1 12:00 UTC):
  am1   mean spread of D−1 hours 00..10 UTC (settled before the gate)
  d2    mean spread of D−2 (all 24 h)
  ew7   mean daily spread over D−8..D−2
  pm2   mean spread of D−2 hours 11..23
  uv run python -I research/sf_leaders_q4/analyze.py
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "sf_leaders_q4"
LEAD = {"gex": "gex", "aLLMighty aLLMonds": "allm", "qs595": "qs595", "Gaians": "gaia", "Mixstars": "mix"}
START, END = "2025-09-04", "2025-10-27"


def load() -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    rows, spreads = [], {}
    for p in sorted(DATA.glob("td_*.json")):
        d = json.loads(p.read_text())
        day = d["day"]
        if not d.get("complete") or not d.get("hours"):
            continue
        sp = np.array([h["spread_eur_mwh"] for h in d["hours"]], float)
        spreads[day] = sp
        b = d["benchmarks"]
        drv = pd.Series([h.get("dominant_driver") for h in d["hours"]]).mode()
        ournet = np.array([h.get("our_net_mwh") or 0.0 for h in d["hours"]], float)
        r = {"day": day, "cap": d["cap_mw"], "regime": d["regime"], "driver": drv.iloc[0] if len(drv) else None,
             "fb": b["full_buy_eur"], "hb": b["hourly_bias_eur"], "oracle": b["oracle_eur"],
             "us": d["our_team"]["pnl_eur"], "us_mw": ournet.mean(),
             "us_buyh": d["our_team"].get("buy_hours"), "us_sellh": d["our_team"].get("sell_hours")}
        for t in d["teams"]:
            k = LEAD.get(t["team_name"])
            if k:
                r[k] = t["pnl_eur"]; r[k + "_mw"] = t["implied_avg_mw"]
        rows.append(r)
    return pd.DataFrame(rows).set_index("day"), spreads


def feats(df: pd.DataFrame, sp: dict) -> pd.DataFrame:
    out = {}
    for day in df.index:
        D = date.fromisoformat(day)
        d1, d2 = str(D - timedelta(1)), str(D - timedelta(2))
        f = {}
        if d1 in sp: f["am1"] = sp[d1][:11].mean()
        if d2 in sp: f["d2"] = sp[d2].mean(); f["pm2"] = sp[d2][11:].mean()
        w = [sp[str(D - timedelta(k))].mean() for k in range(2, 9) if str(D - timedelta(k)) in sp]
        if len(w) >= 4: f["ew7"] = np.mean(w)
        out[day] = f
    return df.join(pd.DataFrame(out).T)


def main() -> None:
    df, sp = load()
    df = feats(df, sp)
    w = df.loc[START:END].copy()
    print(f"days {len(w)} ({w.index[0]}..{w.index[-1]}), cap {sorted(w.cap.unique())}")
    ld = ["gex", "allm", "qs595", "gaia", "mix"]
    print("\n== totals 09-04..10-27 ==")
    print(w[["us", "fb", "hb", "oracle"] + ld].sum().round(0).to_string())
    for a, b in [("2025-09-04", "2025-09-30"), ("2025-10-01", "2025-10-15"), ("2025-10-16", "2025-10-27")]:
        print(a, b, w.loc[a:b, ["us", "fb", "hb", "gex", "allm", "qs595"]].sum().round(-3).to_dict())

    print("\n== regression pnl ≈ a·fb + b·hb (window) ==")
    X = w[["fb", "hb"]].values
    for k in ["us"] + ld:
        y = w[k].values
        c, *_ = np.linalg.lstsq(X, y, rcond=None)
        r2 = 1 - ((y - X @ c) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        print(f"{k:6s} a={c[0]:+.2f} b={c[1]:+.2f} R2={r2:.2f} resid_sum={(y - X @ c).sum():+,.0f}")

    print("\n== side (sign implied_avg_mw) agreement & by regime ==")
    sg = lambda s: np.sign(s.fillna(0))
    w["us_side"] = sg(w.us_mw)
    for k in ld:
        w[k + "_side"] = sg(w[k + "_mw"])
        print(f"{k:6s} same side as us {np.mean(w[k+'_side'] == w.us_side):.2f}  long days {np.mean(w[k+'_side'] > 0):.2f}"
              f"  |mw| mean {w[k+'_mw'].abs().mean():.1f}")
    print(f"us     long days {np.mean(w.us_side > 0):.2f} |mw| mean {w.us_mw.abs().mean():.1f}")
    w["L3"] = w[["gex", "allm", "qs595"]].mean(axis=1)
    w["gap"] = w.L3 - w.us
    w["lead_side"] = np.sign(w[["gex_mw", "allm_mw", "qs595_mw"]].sum(axis=1))
    print("\nregime sums (us, L3 mean, gap):")
    print(w.groupby("regime")[["us", "L3", "gap"]].agg(["sum", "count"]).round(-3).to_string())
    print("\ndriver sums:")
    print(w.groupby("driver")[["us", "L3", "gap"]].sum().round(-3).to_string())

    print("\n== per day ==")
    cols = ["regime", "driver", "fb", "hb", "us", "us_mw", "gex", "gex_mw", "allm", "allm_mw", "qs595", "qs595_mw", "gap"]
    pd.set_option("display.width", 250)
    print(w[cols].round(0).to_string())

    dis = w[(w.lead_side != 0) & (w.lead_side != w.us_side)]
    print(f"\n== disagree days (lead3 net side != ours): {len(dis)}, gap there {dis.gap.sum():+,.0f} of total {w.gap.sum():+,.0f}")
    print("top-10 gap days:\n", w.gap.sort_values(ascending=False).head(10).round(0).to_string())
    print("\n== gate-legal features predicting leader side on disagree days ==")
    for f in ["am1", "d2", "pm2", "ew7"]:
        m = dis[f].notna()
        agree = np.mean(np.sign(dis.loc[m, f]) == dis.loc[m, "lead_side"])
        agree_all = np.mean(np.sign(w[f].dropna()) == w.loc[w[f].notna(), "lead_side"])
        print(f"{f:4s} disagree-days {agree:.2f} (n={m.sum()})  all-days {agree_all:.2f}")
    print("\n== also: our side vs realised (sign fb) ; leader side vs realised ==")
    real = np.sign(w.fb)
    print(f"us {np.mean(w.us_side == real):.2f}  lead3 {np.mean(w.lead_side == real):.2f}  "
          f"on disagree: us {np.mean(dis.us_side == np.sign(dis.fb)):.2f} lead {np.mean(dis.lead_side == np.sign(dis.fb)):.2f}")
    w.to_csv(HERE_OUT, float_format="%.1f")


HERE_OUT = Path(__file__).resolve().parent / "out_days.csv"
if __name__ == "__main__":
    main()
