"""Round 2 step 0: re-measure the one-sided SELL-day leak on all krejzac days to 2027-12-11, and build
/tmp/sell_curves2/krejzac.parquet (per-day label + team PnL/implied MW) for the other scripts.
Side-right = sign(team implied_avg_mw) == side of the day (SELL -> short). No network.
  .venv/bin/python -I research/sell_curves/leak.py > research/sell_curves/out2_leak.txt
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_curves2"); TMP.mkdir(exist_ok=True)
NAMES = {"els": "Els Quantre", "meow": "Meow"}
rows = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    j = json.loads(Path(f).read_text())
    if not j.get("complete"):
        continue
    hs = j["hours"]; y = np.array([h["spread_eur_mwh"] for h in hs], float)
    r = dict(day=j["day"], regime=j["regime"], neg=int((y < 0).sum()), pos=int((y > 0).sum()), ms=float(np.nanmean(y)),
             cap=j.get("cap_mw"), our=j["our_team"]["pnl_eur"], our_net=j["our_team"]["net_mwh"],
             onesh=abs(np.nansum(y)) / np.nansum(np.abs(y)))
    for k, nm in NAMES.items():
        t = [x for x in j["teams"] if x["team_name"].startswith(nm)]
        r[k] = t[0]["pnl_eur"] if t else np.nan
        r[k + "_mw"] = t[0]["implied_avg_mw"] if t else np.nan
    us = [x for x in j["teams"] if x["is_us"]]
    r["our_mw"] = us[0]["implied_avg_mw"] if us else np.nan
    rows.append(r)
K = pd.DataFrame(rows)
K.to_parquet(TMP / "krejzac.parquet")
print(f"krejzac complete days {len(K)} {K.day.min()}..{K.day.max()}")
for th in (0.8, 0.9):
    lab = np.where(K.onesh >= th, np.where(K.ms < 0, "one_sided_sell", "one_sided_buy"), "x")
    agree = ((lab == "one_sided_sell") == (K.regime == "one_sided_sell")).mean()
    print(f"label rule |sum y|/sum|y| >= {th}: SELL agreement {agree:.4f}")


def t(x):
    x = pd.Series(x).dropna()
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan


W = [("r1 2025-01..07-30", "2025-01-01", "2025-07-31"), ("r2 07-31..2026-11-22", "2025-07-31", "2026-11-23"),
     ("r3 ..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..04-30", "2027-04-05", "2027-05-01"),
     ("r3 May-Jun", "2027-05-01", "2027-07-01"), ("r3 Jul-Sep", "2027-07-01", "2027-10-01"),
     ("r3 Oct-12-11", "2027-10-01", "2027-12-12"), ("r3 07-01..12-11 (OOS of the leak)", "2027-07-01", "2027-12-12"),
     ("r3 all", "2026-11-23", "2027-12-12")]
print("\nSELL days: mean EUR/d (t) | side-right share by implied_avg_mw<0 | mean implied MW")
print(f"{'window':36s} {'nS':>3s} {'us':>14s} {'Els':>14s} {'Meow':>14s} | {'us':>5s} {'Els':>5s} {'Meow':>5s} | {'us MW':>6s} {'Els MW':>6s} | allday us")
for nm, a, b in W:
    w = K[(K.day >= a) & (K.day < b)]; s = w[w.regime == "one_sided_sell"]
    if len(s) < 3:
        continue
    f = lambda c: f"{s[c].mean():+7.0f}({t(s[c]):+4.1f})"
    sr = lambda c: (s[c] < 0).mean()
    print(f"{nm:36s} {len(s):3d} {f('our'):>14s} {f('els'):>14s} {f('meow'):>14s} | {sr('our_mw'):.2f}  {sr('els_mw'):.2f}  "
          f"{sr('meow_mw'):.2f}  | {s.our_mw.mean():+6.1f} {s.els_mw.mean():+6.1f} | {w.our.mean():+7.0f} n{len(w)}")
print("\nBUY days for contrast:")
for nm, a, b in W[4:]:
    w = K[(K.day >= a) & (K.day < b)]; s = w[w.regime == "one_sided_buy"]
    print(f"{nm:36s} n{len(s):3d} us {s.our.mean():+7.0f} Els {s.els.mean():+7.0f} Meow {s.meow.mean():+7.0f} "
          f"| us long share {(s.our_mw > 0).mean():.2f} Els {(s.els_mw > 0).mean():.2f}")
print("\nr3 monthly: n SELL, us/Els on SELL days")
r3 = K[K.day >= "2026-11-23"].copy(); r3["mo"] = r3.day.str[:7]
for mo, g in r3.groupby("mo"):
    s = g[g.regime == "one_sided_sell"]
    print(f"  {mo} nS {len(s):2d}/{len(g):2d}  us {s.our.mean():+8.0f} Els {s.els.mean():+8.0f}  us_mw {s.our_mw.mean():+6.1f}")
