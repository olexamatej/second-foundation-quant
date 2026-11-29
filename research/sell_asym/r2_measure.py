"""Round 2 step 1: re-measure the one-sided SELL day leak on all r3 days in the krejzac mirror (to 2027-12-11),
the daily spread skew per era, and whether OUR day-mean payoff is asymmetric (long-day losses fatter than gains).
Inputs: data/krejzac/days/*.json (complete days only), data/history archive prices. No network.
  .venv/bin/python -I research/sell_asym/r2_measure.py > research/sell_asym/out_r2_measure.txt
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats as ss

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_asym2"); TMP.mkdir(exist_ok=True)
TEAMS = {"els": "Els Quantre Fantàstics", "meow": "Meow"}
rows, hrs = [], []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    r = dict(day=d["day"], regime=d["regime"], cap=d["cap_mw"], us=d["our_team"]["pnl_eur"],
             us_mw=(d["our_team"]["net_mwh"] or np.nan) / 24.0, ms=d["benchmarks"]["mean_spread_eur_mwh"])
    tm = {t["team_name"]: t for t in d["teams"]}
    for k, nm in TEAMS.items():
        t = tm.get(nm)
        r[k], r[k + "_mw"] = (t["pnl_eur"], t["implied_avg_mw"]) if t else (np.nan, np.nan)
    rows.append(r)
    for h in d["hours"]:
        hrs.append(dict(day=d["day"], h=h["hour_utc"], y=h["spread_eur_mwh"], q=h["our_net_mwh"], pnl=h["our_pnl_eur"]))
D = pd.DataFrame(rows).set_index("day"); H = pd.DataFrame(hrs)
D.to_parquet(TMP / "kz_days.parquet"); H.to_parquet(TMP / "kz_hours.parquet")
print(f"krejzac complete days {D.index.min()}..{D.index.max()} n {len(D)}")


def tt(x):
    x = pd.Series(x).dropna()
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan


R3 = D[D.index >= "2026-11-23"]
W = [("r3 all 11-23..12-11", "2026-11-23", "2027-12-12"), ("11-23..04-04", "2026-11-23", "2027-04-05"),
     ("May-Jun (task)", "2027-05-01", "2027-07-01"), ("04-05..06-30", "2027-04-05", "2027-07-01"),
     ("OOS 07-01..09-21", "2027-07-01", "2027-09-22"), ("OOS 09-22..12-11", "2027-09-22", "2027-12-12"),
     ("OOS 07-01..12-11", "2027-07-01", "2027-12-12")]
print("\n== Leak: one-sided SELL days, us vs Els vs Meow (EUR/day; side hit = sign(implied MW) == day side)")
print(f"{'window':22s} {'n':>3s} {'us':>8s} {'Els':>8s} {'Meow':>8s} {'gap Els':>8s} {'t':>5s} {'leak/d':>7s} "
      f"{'us MW':>6s} {'Els MW':>6s} {'hit us/Els/Meow (one-sided)':>28s}")
for nm, a, b in W:
    x = R3[(R3.index >= a) & (R3.index < b)]
    s = x[x.regime == "one_sided_sell"]
    os_ = x[x.regime.str.startswith("one_sided")]
    side = np.where(os_.regime == "one_sided_sell", -1, 1)
    hit = [np.mean(np.sign(os_[c]) == side) for c in ("us_mw", "els_mw", "meow_mw")]
    gap = s.us - s.els
    print(f"{nm:22s} {len(s):3d} {s.us.mean():+8.0f} {s.els.mean():+8.0f} {s.meow.mean():+8.0f} {gap.mean():+8.0f} "
          f"{tt(gap):+5.2f} {gap.sum() / max(len(x), 1):+7.0f} {s.us_mw.mean():+6.1f} {s.els_mw.mean():+6.1f} "
          f"{hit[0]:.2f}/{hit[1]:.2f}/{hit[2]:.2f} (n {len(os_)})")
print("\n== All regimes, r3 all and OOS 07-01..12-11 (EUR/day, our implied MW, long share)")
for nm, a, b in (W[0], W[-1]):
    x = R3[(R3.index >= a) & (R3.index < b)]
    for rg in ("one_sided_sell", "one_sided_buy", "mixed"):
        s = x[x.regime == rg]
        print(f"  {nm:20s} {rg:15s} n{len(s):3d} us {s.us.mean():+8.0f} Els {s.els.mean():+8.0f} Meow {s.meow.mean():+8.0f}"
              f" usMW {s.us_mw.mean():+6.1f} long-share {np.mean(s.us_mw > 0):.2f}")
print("\n== Sell days by month (us / Els, EUR/day, n)")
s = R3[R3.regime == "one_sided_sell"]
mo = s.groupby(pd.to_datetime(s.index).to_period("M"))
print("  " + " | ".join(f"{p}: n{len(g)} {g.us.mean() / 1e3:+.1f}k/{g.els.mean() / 1e3:+.1f}k" for p, g in mo))

# ---- skew of daily mean spread per era
fs = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
a = pd.concat([pd.read_parquet(f) for f in fs]); a["t"] = pd.to_datetime(a.delivery_utc, utc=True)
a = a.drop_duplicates("t"); a["day"] = a.t.dt.strftime("%Y-%m-%d")
A = a.groupby("day").spread_eur_mwh.agg(["mean", "count"]); A = A[A["count"] == 24]["mean"]
K = H.groupby("day").y.mean()
ser = pd.concat([A, K[~K.index.isin(A.index)]]).sort_index()
E = [("arch23", "2023", "2024"), ("arch24", "2024", "2025"), ("r1", "2025-01-01", "2025-07-31"),
     ("r2", "2025-07-31", "2026-11-23"), ("r3 ..04-04", "2026-11-23", "2027-04-05"),
     ("r3 04-05..06-30", "2027-04-05", "2027-07-01"), ("r3 07-01..09-21", "2027-07-01", "2027-09-22"),
     ("r3 09-22..12-11", "2027-09-22", "2027-12-12"), ("r3 all", "2026-11-23", "2027-12-12")]
print("\n== Daily mean spread (24 h) by era: skew, kurtosis, tails, and sell-day vs buy-day severity")
for nm, a_, b_ in E:
    x = ser[(ser.index >= a_) & (ser.index < b_)]
    bs = np.array([ss.skew(x.sample(len(x), replace=True, random_state=i)) for i in range(400)])
    print(f"  {nm:16s} n{len(x):4d} sd{x.std():5.1f} skew{ss.skew(x):+5.2f} [{np.quantile(bs, .025):+.2f},"
          f"{np.quantile(bs, .975):+.2f}] kurt{ss.kurtosis(x):+5.1f} p5{x.quantile(.05):+6.1f} p95{x.quantile(.95):+6.1f}"
          f" bot10 {x[x < x.quantile(.1)].mean():+6.1f} top10 {x[x > x.quantile(.9)].mean():+6.1f}"
          f"  semi-dev down/up {np.sqrt(np.mean(np.minimum(x - x.mean(), 0) ** 2)) / np.sqrt(np.mean(np.maximum(x - x.mean(), 0) ** 2)):.2f}")

# ---- our realised day-mean payoff asymmetry (krejzac our_net_mwh)
H["qbar"] = H.groupby("day").q.transform("mean"); H["ybar"] = H.groupby("day").y.transform("mean")
g = H.groupby("day").apply(lambda d: pd.Series(dict(qbar=d.q.mean(), ybar=d.y.mean(), dm=24 * d.q.mean() * d.y.mean(),
                                                    intra=((d.q - d.q.mean()) * (d.y - d.y.mean())).sum(),
                                                    pnl=d.pnl.sum())))
g = g.join(D[["regime", "cap"]]); g.to_parquet(TMP / "g.parquet")
print("\n== Our realised day-mean component dm = 24*qbar*ybar, split by sign of qbar (EUR/day)")
for nm, a_, b_ in E[4:]:
    x = g[(g.index >= a_) & (g.index < b_)]
    out = [f"  {nm:16s} n{len(x):3d} long-share {np.mean(x.qbar > 0):.2f}"]
    for lab, m in (("long", x.qbar > 0), ("short", x.qbar <= 0)):
        s_ = x[m]
        out.append(f"{lab}: n{m.sum():3d} dm {s_.dm.mean():+7.0f} hit {np.mean(np.sign(s_.qbar) == np.sign(s_.ybar)):.2f}"
                   f" win {s_.dm[s_.dm > 0].mean():+7.0f} loss {s_.dm[s_.dm < 0].mean():+7.0f} skew {ss.skew(s_.dm):+.2f}")
    print(" | ".join(out))
