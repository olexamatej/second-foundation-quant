"""Is there an anonymous flow aligned with our sides (a 'twin' such as team gex)? Read-only.
Ours: runs/live/pnl.jsonl (per-hour side/price/mw of the valid revision). Others: live_impact cache/orders_<day>.csv
(team steps extracted from live curves; our own step is in there too and is removed by matching price+mw)."""
import json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
C = ROOT / "research/scripts/live_impact/cache"

ours = []
for l in open(ROOT / "runs/live/pnl.jsonl"):
    r = json.loads(l)
    for h in r["hours"]:
        ours.append(dict(day=r["day"], h=int(h["hour"]), strat=r["strategy"], side=h["side"], price=h["price"], mw=h["mw"]))
ours = pd.DataFrame(ours).drop_duplicates(["day", "h"], keep="last")
ours["sgn"] = np.where(ours.side == "buy", 1, -1)
rows = []
for f in sorted(C.glob("orders_*.csv")):
    o = pd.read_csv(f); o = o[o.side != "buy_cap_est"]
    o["day"] = f.stem[7:]; o["h"] = pd.to_datetime(o.delivery_start).dt.hour
    rows.append(o)
oth = pd.concat(rows)
oth["sgn"] = np.where(oth.side == "buy", 1, -1)
# drop our own step
m = oth.merge(ours[["day", "h", "side", "price", "mw"]], on=["day", "h", "side"], how="left", suffixes=("", "_us"))
own_step = (np.abs(m.price - m.price_us) < 0.006) & (np.abs(m.mw - m.mw_us) < 0.01)
oth = m[~own_step].copy()
print("our steps removed:", int(own_step.sum()), "of", len(ours), "| other team steps:", len(oth))
v2 = ours[ours.strat == "v2"]
oth2 = oth[oth.day.isin(v2.day)]
H = v2.set_index(["day", "h"]).sgn
# per-hour others' order count by side relative to our side
g = oth2.groupby(["day", "h", "sgn"]).mw.agg(["sum", "count"]).unstack(fill_value=0)
g = g.reindex(H.index, fill_value=0)
same = np.where(H.values > 0, g[("sum", 1)].values, g[("sum", -1)].values)
opp = np.where(H.values > 0, g[("sum", -1)].values, g[("sum", 1)].values)
print(f"v2 hours {len(H)}: others' limit MW on OUR side mean {same.mean():.1f}, opposite {opp.mean():.1f}")
# within-hour test: demean by clock hour (both follow the hourly bias)
net = pd.Series(same - opp, index=H.index)
df = pd.DataFrame({"us": H, "net_ours_dir": net, "others_net": g[("sum", 1)] - g[("sum", -1)]})
df["hh"] = df.index.get_level_values(1)
x = df.us - df.groupby("hh").us.transform("mean"); y = df.others_net - df.groupby("hh").others_net.transform("mean")
print("corr(our sign, others' limit net) raw", round(np.corrcoef(df.us, df.others_net)[0, 1], 3), "| within clock hour", round(np.corrcoef(x, y)[0, 1], 3))
# twin signature: per hour, does there exist a single other step on our side with mw within 25 % of ours / price within 3 EUR?
vv = v2.merge(oth2, on=["day", "h"], suffixes=("", "_o"))
vv = vv[vv.side_o == vv.side]
for tol in (0.5, 2.0, 5.0):
    hit = vv[np.abs(vv.price_o - vv.price) <= tol].groupby(["day", "h"]).size()
    print(f"hours with another same-side order priced within ±{tol} EUR of ours: {len(hit)}/{len(v2)}")
vm = vv[(np.abs(vv.mw_o - vv.mw) / vv.mw < 0.02) & (vv.mw < 19.99)]
print("same-side orders with volume within 2 % of our non-capped volume:", len(vm), "hours", vm.groupby(['day','h']).ngroups,
      "of non-capped hours", int((v2.mw < 19.99).sum()))
print(vm[["day", "h", "side", "price", "mw", "price_o", "mw_o"]].head(15).to_string(index=False))
# placebo: our side vs same hour shifted day (lagged copy of us)
for lag in (0, 1, 2):
    Hs = v2.assign(d=pd.to_datetime(v2.day) + pd.Timedelta(days=lag)).assign(day=lambda t: t.d.dt.strftime("%Y-%m-%d")).set_index(["day", "h"]).sgn
    j = pd.concat([Hs.rename("us"), (g[("sum", 1)] - g[("sum", -1)]).rename("o")], axis=1).dropna()
    if lag:
        gg = oth[oth.day.isin(j.index.get_level_values(0))].groupby(["day", "h", "sgn"]).mw.sum().unstack(fill_value=0)
        j = pd.concat([Hs.rename("us"), (gg.get(1, 0) - gg.get(-1, 0)).rename("o")], axis=1).dropna()
    j["hh"] = j.index.get_level_values(1)
    xx = j.us - j.groupby("hh").us.transform("mean"); yy = j.o - j.groupby("hh").o.transform("mean")
    print(f"our side at D−{lag} vs others' net at D: within-hour corr {np.corrcoef(xx, yy)[0, 1]:+.3f} (n={len(j)})")
# size of the aligned block: regress others_net on our sign within hour
b = np.polyfit(x, y, 1)[0]
print(f"within-hour slope: others' limit net moves {b:.1f} MW per unit of our sign (i.e. ~{b:.0f} MW aligned flow)")
