"""E4 descriptive: top-5 teams vs us on the latest 120 complete krejzac days (RELAY data: published team day PnL).
Per-team hourly positions are not published, so team exposure per (UTC block x side of OUR position) is estimated by
regressing team day PnL on Z_{d,b,side} = sum_{h in b, our side} sign(our_net_h) * spread_h (no intercept).
Coefficient = effective MW the team holds in OUR direction in that block/side (negative = opposite / sits out less).
  .venv/bin/python -I research/deep_audit/r4_E4/teams.py
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path("/tmp/r4_E4"); OUT.mkdir(exist_ok=True)
BLK = [(6, 9), (10, 15), (16, 19), (20, 23), (0, 5)]
BN = ["06-09", "10-15", "16-19", "20-23", "00-05"]
def blk(h): return next(i for i, (a, b) in enumerate(BLK) if a <= h <= b)

days = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.loads(Path(f).read_text())
    if d.get("complete") and len(d.get("hours", [])) == 24:
        days.append(d)
days = days[-120:]
print(f"window {days[0]['day']}..{days[-1]['day']} n {len(days)} caps {sorted({d['cap_mw'] for d in days})}")

T, H = [], []
for d in days:
    for t in d["teams"]:
        T.append(dict(day=d["day"], team=t["team_name"], us=t["is_us"], pnl=t["pnl_eur"], mw=t.get("implied_avg_mw"),
                      style=t.get("inferred_style"), cap=d["cap_mw"]))
    for h in d["hours"]:
        H.append(dict(day=d["day"], hour=h["hour_utc"], spread=h["spread_eur_mwh"], q=h["our_net_mwh"], pnl=h["our_pnl_eur"]))
T, H = pd.DataFrame(T), pd.DataFrame(H)
us = T[T.us].team.iloc[0]
tot = T.groupby("team").pnl.sum().sort_values(ascending=False)
top5 = [t for t in tot.index if t != us][:5]
print("\nwindow total PnL (k€):", ", ".join(f"{t} {v/1e3:.0f}" for t, v in tot.head(8).items()), f"| us ({us}) {tot[us]/1e3:.0f} rank {list(tot.index).index(us)+1}")

P = T.pivot_table(index="day", columns="team", values="pnl")
MW = T.pivot_table(index="day", columns="team", values="mw")
fullabs = H.assign(a=H.spread.abs()).groupby("day").a.sum()  # oracle €/MW
rows = []
for t in top5 + [us]:
    x = P[t]
    rows.append(dict(team=t, mean=x.mean(), sd=x.std(), hit=(x > 0).mean(), sitout=(x.abs() < 1).mean(),
                     mw_cov=MW[t].notna().mean(), mw_med=MW[t].median(), capture=(x / (fullabs * days[-1]["cap_mw"])).mean(),
                     corr_us=x.corr(P[us]), worst5=x.nsmallest(5).mean(), best5=x.nlargest(5).mean()))
print("\nday-level:\n" + pd.DataFrame(rows).round(3).to_string(index=False))
print("styles:", {t: T[T.team == t]["style"].value_counts().head(2).to_dict() for t in top5 + [us]})

# our hourly PnL / MWh by block x side
H["b"] = H.hour.map(blk); H["side"] = np.sign(H.q)
g = H[H.side != 0].groupby(["b", "side"]).agg(n=("q", "size"), mw=("q", lambda v: v.abs().mean()), pnl_d=("pnl", "sum"),
                                              mwh=("q", lambda v: v.abs().sum()))
g["eur_mwh"] = g.pnl_d / g.mwh; g["pnl_d"] /= len(days)
print("\nUS by block x side (FILLS from krejzac our_net): €/day, €/MWh, mean |MW|, hours\n" + g.round(1).to_string())
print(f"US flat hours share {(H.side == 0).mean():.2f}")

# exposure regression
H["key"] = H.b.astype(str) + np.where(H.side > 0, "B", np.where(H.side < 0, "S", "0"))
Z = H[H.side != 0].assign(z=lambda x: x.side * x.spread).pivot_table(index="day", columns="key", values="z", aggfunc="sum").fillna(0)
# flat hours: their unsigned spread (others could trade where we don't)
Z0 = H[H.side == 0].pivot_table(index="day", columns="b", values="spread", aggfunc="sum").fillna(0)
Z0.columns = [f"{c}F" for c in Z0.columns]
X = Z.join(Z0, how="left").fillna(0)
X = X.loc[:, (X != 0).sum() >= 15]
co, contr = {}, {}
for t in top5 + [us]:
    y = P[t].reindex(X.index)
    m = y.notna()
    b, *_ = np.linalg.lstsq(X[m].to_numpy(), y[m].to_numpy(), rcond=None)
    co[t] = pd.Series(b, X.columns)
    contr[t] = (X[m] * b).mean()  # €/day attributed
    r2 = 1 - ((y[m] - X[m] @ b) ** 2).sum() / ((y[m] - y[m].mean()) ** 2).sum()
    print(f"R2 {t}: {r2:.2f}")
C = pd.DataFrame(co); C.index = [f"{BN[int(k[0])]}{k[1]}" for k in C.index]
A = pd.DataFrame(contr); A.index = C.index
print("\neffective MW in OUR direction by block/side (B=we buy, S=we sell, 0=we flat → MW long) [RELAY+PROXY]\n" + C.round(1).to_string())
print("\n€/day attributed by block/side\n" + A.round(0).to_string())
C.to_csv(OUT / "teams_coef.csv"); A.to_csv(OUT / "teams_contr.csv")
