"""Synthesizer overlap check: do the two strongest day-hour candidates (solar anomaly fade from opp180_ourpnl and the
gated residual-shape tilt res14 c2 from opp180_dachg / opp180_night) add up, or are they one bet?
Both are scored as increments on our realised hourly net: delta = (q+c)(y-K c) - q y  (y already holds our impact).
Inputs: data/opp180_night/hourly.parquet (spread, c_residual, our_net to 2027-06-28),
        research/opp180_ourpnl/cache/r3_*.json + data/live180_incr/r2_*.csv (gate provider solar forecasts).
Signals use spreads/components of days <= D-2 and brief forecasts of D only."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
X = pd.read_parquet(ROOT / "data/opp180_night/hourly.parquet")
X["day"] = pd.to_datetime(X.day)
P = lambda c: X.pivot_table(index="day", columns="h", values=c).asfreq("D")
Y, Q, R = P("spread"), P("our_net").fillna(0.0), P("c_residual")
DAYH = np.array([6 <= h <= 23 for h in range(24)], float)
SOLH = np.array([6 <= h <= 19 for h in range(24)], float)

# res14 c2 with L56 own-PnL gate (opp180_dachg definition)
RD = R.sub(R.mean(1), axis=0)
res14 = RD.shift(2).rolling(14, min_periods=7).mean().fillna(0.0)
YD = Y.sub(Y.mean(1), axis=0)
g = (res14 * YD).sum(1).shift(2).rolling(56, min_periods=10).mean()
c_res = 2.0 * res14.mul((g > 0).astype(float), axis=0) * DAYH

# solar anomaly fade G10 clip 40 (opp180_ourpnl definition)
def arr(s): return np.array([np.mean(json.loads(x)) if isinstance(x, str) else np.nan for x in s])
r2 = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv")))])
r2 = pd.DataFrame({"t": pd.to_datetime(r2.delivery_utc, utc=True), "sfc": arr(r2["forecasts.solar.forecasters_mw"])})
rows = [dict(t=pd.Timestamp(r["delivery_utc"]), sfc=np.mean(((r.get("forecasts") or {}).get("solar") or {}).get("forecasters_mw") or [np.nan]))
        for fn in sorted((ROOT / "research/opp180_ourpnl/cache").glob("r3_*.json")) for r in json.loads(fn.read_text())]
F = pd.concat([r2, pd.DataFrame(rows)]).drop_duplicates("t", keep="last")
F["day"], F["h"] = F.t.dt.floor("D").dt.tz_localize(None), F.t.dt.hour
S = F.pivot_table(index="day", columns="h", values="sfc").asfreq("D").reindex(Y.index)
dev = S - S.shift(2).rolling(14, min_periods=7).mean()
c_sol = (-10 * dev / 1000).clip(-40, 40).fillna(0.0) * SOLH

def delta(c, K): return ((Q + c) * (Y - K * c) - Q * Y).sum(1, min_count=1)
def tt(s): s = s.dropna(); return s.mean() / (s.std() / np.sqrt(len(s)))
PER = {"r2": ("2025-07-31", "2026-11-22"), "r3": ("2026-11-23", "2027-06-28"), "May-Jun": ("2027-05-01", "2027-06-28")}
out = []
for K in (0.0195, 0.03):
    ds, dr, db = delta(c_sol, K), delta(c_res, K), delta(c_sol + c_res, K)
    for n, (a, b) in PER.items():
        m = (ds.index >= a) & (ds.index <= b)
        s, r, both = ds[m], dr[m], db[m]
        ex5 = both.dropna().sort_values().iloc[:-5].mean()
        out.append(f"K {K} {n:7s} sol {s.mean():6,.0f} (t {tt(s):+.2f}) | res {r.mean():6,.0f} (t {tt(r):+.2f}) | "
                   f"both {both.mean():6,.0f} (t {tt(both):+.2f}, ex5 {ex5:6,.0f}) | corr(daily) {s.corr(r):+.2f} | "
                   f"corr(hourly c) {np.corrcoef(c_sol[m].values.ravel(), c_res[m].values.ravel())[0, 1]:+.2f}")
txt = "\n".join(out); print(txt); (Path(__file__).parent / "out_overlap.txt").write_text(txt + "\n")
