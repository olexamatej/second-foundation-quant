"""Pre-registered solar legs (README) as a market-order increment over the logged live book, re-cleared on released curves."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
OUT = Path(__file__).parent


def load(p):
    d = pd.read_csv(p)
    t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour, "m": t.dt.month})
    o["da"] = d["market.day_ahead_price_eur_mwh"]; o["s"] = d["market.spread_eur_mwh"]
    arr = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in d["forecasts.solar.forecasters_mw"]], float)
    o["p1"] = arr[:, 0] / 1000; o["dav"] = d["forecasts.solar.da_view_mw"] / 1000
    return o


def legs(d):
    """d: hourly frame with day, h, m, dav, p1 (GW). Returns dict name -> leg MW at 180 MW scale (season-gated)."""
    piv = d.pivot_table(index="day", columns="h", values="dav")
    piv = piv.reindex(pd.date_range(piv.index.min(), piv.index.max()).strftime("%Y-%m-%d"))  # calendar days
    m21 = piv.rolling(21, min_periods=7).mean().shift(1)       # D-21..D-1
    q90 = piv.rolling(21, min_periods=7).quantile(0.9).shift(1)
    key = pd.MultiIndex.from_arrays([d.day, d.h])
    m = m21.stack().reindex(key).values; q = q90.stack().reindex(key).values
    anom = np.where(q > 1.0, d.dav.values - m, 0.0); anom = np.nan_to_num(anom)
    summer = d.m.isin([4, 5, 6, 7, 8, 9]).values
    S8 = np.clip(-8 * anom, -50, 50); S16 = np.clip(-16 * anom, -100, 100)
    P = np.clip(-20 * np.nan_to_num(d.p1.values - d.dav.values), -50, 50)
    L = {"S8": S8, "S16": S16, "P": P, "SP": np.clip(S8 + P, -100, 100)}
    return {k: v for k, v in L.items()}, summer


def main():
    d = pd.concat([load("/tmp/sfk/full_r2.csv"), load("/tmp/sfk/full_r3.csv")], ignore_index=True).sort_values("t").reset_index(drop=True)
    L, summer = legs(d)
    for k, v in L.items():
        d[k] = v
    d["summer"] = summer
    d["rt"] = d.da + d.s
    F = d.set_index("t")
    books, nets = rc.own_books(); cf = rc.curves()
    mkt = lambda q: [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    rows = []
    for day, f in sorted(cf.items()):
        if day not in books or day < "2026-04-01":
            continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index:
                continue
            r = F.loc[t]
            if not np.isfinite(r.rt):
                continue
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
            Sb, Db = rc.strip(pp, S, D, live)
            rec = dict(day=day, h=t.hour, rt=r.rt, da=r.da, q_own=q_own, summer=r.summer)
            q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
            for k in L:
                leg = float(np.clip(q_own + sc * r[k], -cap, cap) - q_own)
                rec[k + "|leg"] = leg
                if abs(leg) < 0.1:
                    rec[k + "|q"], rec[k + "|cp"] = q, cp
                else:
                    rec[k + "|q"], rec[k + "|cp"] = rc.reclear(pp, Sb, Db, live + mkt(leg))
            rows.append(rec)
    R = pd.DataFrame(rows); R.to_parquet(OUT / "reclear.parquet")
    print("rows", len(R), R.day.min(), R.day.max(), "self-check OWN q vs q_own |diff|<0.5:", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))


if __name__ == "__main__":
    main()
