"""H4: does gate-legal crowd net (D-1 same hour, decoded curves) explain our Ŝ error (spread - Ŝ)? Ŝ from VM v2rb_shat.jsonl copy."""
import json, sys, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from analyse import ols  # noqa
d = pd.read_csv(Path(__file__).parent / "out/flow.csv")
rows = [json.loads(x) for x in open(sys.argv[1]) if x.strip()]
s = pd.DataFrame(rows); s["t"] = pd.to_datetime(s.delivery_utc, utc=True)
col = next(c for c in ("shat", "s_hat", "S_hat", "Shat") if c in s.columns)
s = s.drop_duplicates("t", keep="last"); s["day"] = s.t.dt.strftime("%Y-%m-%d"); s["hour"] = s.t.dt.hour
p = d.pivot(index="day", columns="hour", values="crowd").sort_index().shift(1).stack().rename("lag").reset_index()
m = d.merge(p, on=["day", "hour"]).merge(s[["day", "hour", col]], on=["day", "hour"]).dropna(subset=["spread", "lag", col])
m["res"] = m.spread - m[col]
for cap, g in m.groupby("cap"):
    b, t = ols(g.res, g.lag, g.day.values)
    c = np.corrcoef(g[col], g.lag)[0, 1]
    print(f"cap {cap:g} days {g.day.nunique()}: (spread-Ŝ) ~ crowd_lag1 {b:+.4f}/MW t {t:+.2f}; corr(Ŝ, crowd_lag1) {c:+.2f}")

# leave-one-day-out k, sign-PnL proxy (60 MW per hour at sign of Ŝ vs Ŝ - k*lag), paired daily
from scipy import stats
for cap, g in m.groupby("cap"):
    out = []
    for day in g.day.unique():
        tr, te = g[g.day != day], g[g.day == day]
        k = -np.polyfit(tr.lag, tr.res, 1)[0]
        s2 = te[col] - k * te.lag
        out.append(dict(day=day, k=k, base=(np.sign(te[col]) * te.spread).sum() * cap,
                        new=(np.sign(s2) * te.spread).sum() * cap,
                        hit0=(np.sign(te[col]) == np.sign(te.spread)).mean(), hit1=(np.sign(s2) == np.sign(te.spread)).mean()))
    o = pd.DataFrame(out); dlt = o.new - o.base
    t = dlt.mean() / (dlt.std(ddof=1) / np.sqrt(len(dlt)))
    ex = dlt.drop(dlt.nlargest(5).index)
    print(f"cap {cap:g} LODO: k mean {o.k.mean():+.4f}  Δ {dlt.sum()/1e3:+.0f}k EUR over {len(o)} d  t {t:+.2f}  ex-top5 {ex.sum()/1e3:+.0f}k  hit {o.hit0.mean():.3f}->{o.hit1.mean():.3f}")
