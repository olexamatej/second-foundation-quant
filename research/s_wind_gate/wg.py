"""PREREG.md variants V1..V4: midday (08-15) wind gate as a market-order increment over logged live net, exact curve re-clear."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT / "research/t_summer_solar"))
import reclear as M
rc = M.rc; OUT = Path(__file__).parent
NAMES = ["V1", "V2", "V3", "V4"]

def wind_frame(p):
    d = pd.read_csv(p, usecols=["delivery_utc", "forecasts.wind.forecasters_mw", "forecasts.wind.da_view_mw"])
    t = pd.to_datetime(d.delivery_utc, utc=True)
    arr = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in d["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour, "pm": arr.mean(1) / 1e3, "wv": d["forecasts.wind.da_view_mw"].values / 1e3})

def signals(w):
    w = w.sort_values("t").drop_duplicates("t")
    p0 = w[w.h == 0].set_index("day").pm; p23 = w[w.h == 23].set_index("day").pm
    prev = p23.copy(); prev.index = (pd.to_datetime(prev.index) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    z = ((p0 - prev.reindex(p0.index)) - 0.3) / 2.3
    m = w[w.h.between(8, 15)]; dv = (m.pm - m.wv).groupby(m.day).mean()
    return pd.DataFrame({"z": z, "dv": dv})

def target(q_own, h, sig, sc):
    """dict name -> new q (before ±cap clip). sc = cap/180."""
    out = {n: q_own for n in NAMES}
    if not (8 <= h <= 15) or sig is None: return out
    z, dv = sig
    if np.isfinite(z):
        if z < -0.5: out["V1"] = min(q_own, 0.0)
        out["V2"] = q_own + sc * float(np.clip(40 * z, -60, 60))
    if np.isfinite(dv):
        if dv > 0.5: out["V3"] = min(q_own, 0.0)
        out["V4"] = q_own + sc * float(np.clip(-30 * dv, -60, 60))
    return out

if __name__ == "__main__":
    w = pd.concat([wind_frame("/tmp/sfk/full_r2.csv"), wind_frame("/tmp/sfk/full_r3.csv")]); S = signals(w); S.to_parquet(OUT / "signals.parquet")
    d = pd.concat([M.load("/tmp/sfk/full_r2.csv"), M.load("/tmp/sfk/full_r3.csv")]).sort_values("t").drop_duplicates("t"); d["rt"] = d.da + d.s; F = d.set_index("t")
    books, nets = rc.own_books(); cf = rc.curves()
    mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    rows = []
    for day, f in sorted(cf.items()):
        if day not in books or day < "2026-04-01": continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = cap / 180
        sig = tuple(S.loc[day]) if day in S.index else None
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index or not np.isfinite(F.loc[t].rt): continue
            pp = np.asarray(pr["price_eur_mwh"], float); Sx = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
            Sb, Db = rc.strip(pp, Sx, D, live)
            rec = dict(day=day, h=t.hour, rt=F.loc[t].rt, q_own=q_own)
            q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
            for n, qt in target(q_own, t.hour, sig, sc).items():
                leg = float(np.clip(qt, -cap, cap) - q_own); rec[n + "|leg"] = leg
                rec[n + "|q"], rec[n + "|cp"] = (q, cp) if abs(leg) < 0.1 else rc.reclear(pp, Sb, Db, live + mkt(leg))
            rows.append(rec)
    R = pd.DataFrame(rows); R.to_parquet(OUT / "reclear.parquet")
    print("rows", len(R), R.day.min(), R.day.max(), "selfcheck", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))
