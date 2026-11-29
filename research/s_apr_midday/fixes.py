"""Pre-registered F1-F3 (PREREG.md): midday shape fixes as market-order increments over the logged live book."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "research/t_summer_solar")); import reclear as M
rc = M.rc
NAMES = ["F1", "F2", "F3"]

def load(p):
    if "r3new" in p:
        x = pd.read_csv(p); t = pd.to_datetime(x.delivery_utc, utc=True)
        o = pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour, "m": t.dt.month, "da": x["market.day_ahead_price_eur_mwh"],
                          "s": x["market.spread_eur_mwh"], "dav": x["forecasts.solar.da_view_mw"] / 1e3})
    else:
        o = M.load(p)
    d = pd.read_csv(p, usecols=["forecasts.solar.realised_mw", "team.net_energy_mwh"])
    o["sr"] = d["forecasts.solar.realised_mw"].values / 1e3; o["qa"] = d["team.net_energy_mwh"].values; return o

def fixlegs(d):
    d = d[d.s.notna()].copy()
    P = d.pivot_table(index="day", columns="h", values="s"); P = P.sub(P.mean(axis=1), axis=0)
    P = P.reindex(pd.date_range(P.index.min(), P.index.max()).strftime("%Y-%m-%d"))
    key = pd.MultiIndex.from_arrays([d.day, d.h])
    sh = {N: P.shift(2).rolling(N, min_periods=max(5, N // 2)).mean().stack().reindex(key).values for N in (14, 28)}
    md = d[d.h.between(8, 15)].groupby("day").agg(sr=("sr", "mean"), dv=("dav", "mean"))
    md = md.reindex(P.index); e = md.sr - md.dv
    b3 = e.shift(2).rolling(3, min_periods=2).mean(); b14 = e.shift(2).rolling(14, min_periods=7).mean()
    flip = ((np.sign(b3) != np.sign(b14)) & (b3.abs() >= 0.3)).astype(float)
    mid = d.h.between(8, 15).values
    s14 = np.nan_to_num(sh[14]); s28 = np.where(np.isnan(sh[28]), s14, sh[28])
    d["F1"] = np.where(mid, np.clip(2 * s14, -20, 20) - 2 * s14, 0)
    d["F2"] = np.where(mid, -2 * s14 * d.day.map(flip).fillna(0).values, 0)
    d["F3"] = np.where(mid, s28 - s14, 0)
    d["rt"] = d.da + d.s
    return d

if __name__ == "__main__":
    d = pd.concat([load("/tmp/sfk/full_r2.csv"), load("/tmp/sfk/full_r3.csv"), load("/tmp/sfk/cmp/r3new.csv")], ignore_index=True)
    d = d.sort_values("t").drop_duplicates("t", keep="last").reset_index(drop=True)
    d = fixlegs(d); d.to_parquet(OUT / "fixlegs.parquet")
    F = d.set_index("t"); books, nets = rc.own_books(); cf = rc.curves()
    mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    rows = []
    for day, f in sorted(cf.items()):
        if day not in books or day < "2026-04-01": continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index or not (8 <= t.hour <= 15): continue
            r = F.loc[t]
            if not np.isfinite(r.rt): continue
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
            Sb, Db = rc.strip(pp, S, D, live)
            rec = dict(day=day, h=t.hour, rt=r.rt, q_own=q_own, sc=sc)
            q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
            for k in NAMES:
                leg = float(np.clip(q_own + sc * r[k], -cap, cap) - q_own); rec[k + "|leg"] = leg
                rec[k + "|q"], rec[k + "|cp"] = (q, cp) if abs(leg) < 0.1 else rc.reclear(pp, Sb, Db, live + mkt(leg))
            rows.append(rec)
    R = pd.DataFrame(rows); R.to_parquet(OUT / "reclear.parquet")
    print("rows", len(R), R.day.min(), R.day.max(), "selfcheck", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))
