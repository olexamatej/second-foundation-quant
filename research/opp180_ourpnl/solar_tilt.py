"""Candidate fix for the solar-day leak: q_h += -G MW per GW of (provider-mean solar forecast for hour h of D
 - mean of the same hour's forecast over D-15..D-2), hours 06-19, clipped at +-CL MW. Gate-legal (brief forecasts + D-2).
Standalone proxy pnl = c*(y + K*q_us) - K*c^2 (own logged impact removed)."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
r2 = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv")))])
def arr(s): return np.array([np.mean(json.loads(x)) if isinstance(x, str) else np.nan for x in s])
r2 = pd.DataFrame({"t": pd.to_datetime(r2.delivery_utc, utc=True), "y": r2["market.spread_eur_mwh"],
                   "q": r2["team.net_energy_mwh"], "sfc": arr(r2["forecasts.solar.forecasters_mw"])})
rows = []
for fn in sorted((HERE / "cache").glob("r3_*.json")):
    for r in json.loads(fn.read_text()):
        fc = r.get("forecasts") or {}
        rows.append(dict(t=pd.Timestamp(r["delivery_utc"]), y=(r.get("market") or {}).get("spread_eur_mwh"),
                         q=(r.get("team") or {}).get("net_energy_mwh"),
                         sfc=np.mean((fc.get("solar") or {}).get("forecasters_mw") or [np.nan])))
d = pd.concat([r2, pd.DataFrame(rows)]).dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t")
d["q"] = d.q.fillna(0.0)
d["day"], d["h"] = d.t.dt.floor("D").dt.tz_localize(None), d.t.dt.hour
S = d.pivot_table(index="day", columns="h", values="sfc").asfreq("D")
base = S.shift(2).rolling(14, min_periods=7).mean()
dev = (S - base).stack().rename("dev")
d = d.join(dev, on=["day", "h"])
P = {"r2 (60MW)": ("2025-07-31", "2026-11-22"), "r3 hist": ("2026-11-23", "2027-04-30"), "May-Jun": ("2027-05-01", "2027-06-30")}
def tt(s): return s.mean() / (s.std() / np.sqrt(len(s)))
out = []
for G, CL in [(10, 40), (20, 60), (5, 20)]:
    for K in (0.0195, 0.03):
        c = np.where(d.h.between(6, 19), (-G * d.dev / 1000).clip(-CL, CL), 0.0)
        c = np.nan_to_num(c)
        leg = pd.Series(c * (d.y + K * d.q) - K * c ** 2, index=d.index)
        res = []
        for n, (a, b) in P.items():
            m = (d.day >= a) & (d.day <= b)
            s = leg[m].groupby(d.day[m]).sum()
            ex5 = s.sort_values().iloc[:-5].mean()
            res.append(f"{n} {s.mean():7,.0f} (t {tt(s):+.2f}, ex5 {ex5:6,.0f}, |MW| {np.abs(c[m]).mean():.1f})")
        out.append(f"G {G} MW/GW clip {CL} K {K}: " + " | ".join(res))
txt = "\n".join(out); print(txt); (HERE / "solar_tilt.txt").write_text(txt + "\n")

# --- robustness for the primary G 10 / clip 40 ---
out2 = []
def legs(devcol, K=0.0195, G=10, CL=40):
    c = np.nan_to_num(np.where(d.h.between(6, 19), (-G * d[devcol] / 1000).clip(-CL, CL), 0.0))
    return c, pd.Series(c * (d.y + K * d.q) - K * c ** 2, index=d.index)
c, leg = legs("dev")
for n, (a, b) in P.items():
    m = (d.day >= a) & (d.day <= b); s = leg[m].groupby(d.day[m]).sum()
    mp = s.groupby(s.index.to_period("M")).mean()
    out2.append(f"{n}: months + {(mp > 0).sum()}/{len(mp)}, halves {s.iloc[:len(s)//2].mean():,.0f} / {s.iloc[len(s)//2:].mean():,.0f}")
# placebo: the same tilt built from a forecast 7 days earlier (wrong day)
d["dev_pl"] = d.groupby("h").dev.shift(7 * 1)  # rows are hourly per h, so shift(7) within hour = 7 days back
_, pl = legs("dev_pl")
for n, (a, b) in P.items():
    m = (d.day >= a) & (d.day <= b); s = pl[m].groupby(d.day[m]).sum()
    out2.append(f"placebo dev(D-7) {n}: {s.mean():,.0f} (t {tt(s):+.2f})")
# paired delta on top of our realised book (y already holds our impact; extra c moves it by -K*c)
for K in (0.0195, 0.03):
    m = (d.day >= "2027-05-01") & (d.day <= "2027-06-30")
    dl = ((d.q + c) * (d.y - K * c) - d.q * d.y)[m].groupby(d.day[m]).sum()
    out2.append(f"delta on realised book May-Jun K {K}: {dl.mean():,.0f}/day (t {tt(dl):+.2f}, ex-top5 {dl.sort_values().iloc[:-5].mean():,.0f})")
    m = (d.day >= "2027-01-02") & (d.day <= "2027-04-30")
    dl = ((d.q + c) * (d.y - K * c) - d.q * d.y)[m].groupby(d.day[m]).sum()
    out2.append(f"delta on realised book r3 Jan-Apr K {K}: {dl.mean():,.0f}/day (t {tt(dl):+.2f})")
txt2 = "\n".join(out2); print(txt2)
(HERE / "solar_tilt.txt").write_text(txt + "\n\n" + txt2 + "\n")

# month table r3 and day-type split May-Jun (solar/wind/other from attrib days csv)
s3 = leg[(d.day >= "2026-11-23")].groupby(d.day[d.day >= "2026-11-23"]).sum()
mt = s3.groupby(s3.index.to_period("M")).agg(["mean", "size"]).round(0)
C = pd.read_csv(HERE / "days_2027-05-01_2027-06-30.csv", index_col=0, parse_dates=True)
C["solar_tilt"] = s3.reindex(C.index)
txt3 = "r3 month table (G10, K 0.0195):\n" + mt.to_string() + "\n\nMay-Jun solar tilt by day type (EUR/day):\n" + \
       C.groupby("drv").solar_tilt.agg(["mean", "size"]).round(0).to_string() + "\n" + \
       C.groupby("regime").solar_tilt.agg(["mean", "size"]).round(0).to_string()
print(txt3)
(HERE / "solar_tilt.txt").write_text(txt + "\n\n" + txt2 + "\n\n" + txt3 + "\n")
