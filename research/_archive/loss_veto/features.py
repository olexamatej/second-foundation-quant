"""Per-day gate-known features for settled 60 MW live days, joined to our published PnL.

Usage: python3 -I research/loss_veto/features.py <teams.json> <out.csv>
Reads data/market_index/live.sqlite3 read-only. Features use only the gate brief of day D
(outlook forecasts) and the brief of D-1, plus DA/realised hours of D-2 (fully settled at gate).
"""
import csv, json, sqlite3, statistics as st, sys, datetime as dt

teams = json.load(open(sys.argv[1]))
rows = {r["day"]: r for r in teams["daily"] if r["cap_mw"] == 60 and r["settled_hours"] == 24 and r["our_pnl_eur"] is not None}
c = sqlite3.connect("file:data/market_index/live.sqlite3?mode=ro", uri=True)

def brief(day):
    r = c.execute("select payload_json from briefs where delivery_day=? order by id desc limit 1", (day,)).fetchone()
    return json.loads(r[0]) if r else None

def agg(b):
    o = b["outlook"]
    f = {}
    for k in ("wind", "solar", "load"):
        per = [[h[f"{k}_forecaster_{i}"] for h in o] for i in range(1, 5)]
        means = [st.mean(x) for x in per]
        f[f"{k}_mean"] = st.mean(means)
        hourly_sd = [st.pstdev([per[i][t] for i in range(4)]) for t in range(len(o))]
        f[f"{k}_dis"] = st.mean(hourly_sd)  # mean cross-provider sd, MW
        f[f"{k}_dis_rel"] = f[f"{k}_dis"] / max(f[f"{k}_mean"], 1.0)
        f[f"{k}_range"] = max(means) - min(means)
    f["thermal"] = st.mean(h["thermal_announced_mw"] for h in o)
    f["resid"] = f["load_mean"] - f["wind_mean"] - f["solar_mean"]
    return f

def hours(day):
    # latest complete release for the day
    r = c.execute("select id from releases where delivery_day=? and complete=1 and voided_by is null order by id desc limit 1", (day,)).fetchone()
    if not r: return None
    return c.execute("select day_ahead_price_eur_mwh, spread_eur_mwh from hourly where release_id=?", (r[0],)).fetchall()

out = []
for day, r in sorted(rows.items()):
    b = brief(day)
    if not b: continue
    d = dt.date.fromisoformat(day)
    f = agg(b)
    bp = brief((d - dt.timedelta(days=1)).isoformat())
    if bp:
        fp = agg(bp)
        for k in ("wind_mean", "solar_mean", "load_mean", "thermal", "resid"):
            f[f"d_{k}"] = f[k] - fp[k]
    h2 = hours((d - dt.timedelta(days=2)).isoformat())
    if h2:
        f["da_lag2"] = st.mean(x[0] for x in h2 if x[0] is not None)
        sp = [x[1] for x in h2 if x[1] is not None]
        f["spread_lag2"] = st.mean(sp) if sp else None
    h0 = hours(day)
    if h0:
        sp = [x[1] for x in h0 if x[1] is not None]
        f["spread_day"] = st.mean(sp) if sp else None  # outcome, not gate-known
    f.update(day=day, dow=d.weekday(), pnl=r["our_pnl_eur"], net=r["our_net_mwh"], gross=r["our_gross_mwh"],
             full_buy=r["full_buy_eur"], regime=r["regime"], driver=r["dominant_driver"], strategy=r["strategy"],
             median=r["median_pnl_eur"])
    out.append(f)

keys = sorted({k for f in out for k in f})
with open(sys.argv[2], "w", newline="") as fh:
    w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(out)
print(len(out), "days ->", sys.argv[2])
