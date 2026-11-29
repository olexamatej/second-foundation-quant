"""Who wins while we draw down? Team x day panel from data/krejzac; our three worst episodes vs the median.
Implied side per team-day = pnl / |full_buy| (+1 = full buy-equivalent, -1 = full sell). Read-only.
  .venv/bin/python research/krejzac/dd_who.py
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ov = json.loads((ROOT / "data/krejzac/overview_all.json").read_text())
D = pd.DataFrame(ov["daily"]).assign(day=lambda x: pd.to_datetime(x.day)).set_index("day").sort_index()
D = D[D.settled_hours == 24] if "settled_hours" in D else D
rows = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    j = json.loads(Path(f).read_text())
    if not j.get("complete"):
        continue
    for t in j["teams"]:
        rows.append({"day": pd.Timestamp(j["day"]), "team": t["team_name"], "us": t["is_us"], "pnl": t["pnl_eur"]})
T = pd.DataFrame(rows).pivot_table(index="day", columns="team", values="pnl")
us = [c for c in T if c == "bahnaci.cz"] or [pd.DataFrame(rows).query("us").team.iloc[0]]
US = us[0]
fb = D.full_buy_eur.reindex(T.index)
side = T.div(fb.abs().replace(0, np.nan), axis=0)          # implied side
mkt = np.sign(fb)                                           # realised direction of the day
vs_med = T[US] - T.median(axis=1)

# worst non-overlapping 30-day windows of us vs median
r = vs_med.rolling(30).sum(); eps = []
while len(eps) < 4:
    e = r.idxmin(); eps.append((e - pd.Timedelta(days=29), e)); r[(r.index > e - pd.Timedelta(days=60)) & (r.index < e + pd.Timedelta(days=30))] = np.nan
eps.sort()
active = T.notna().mean() > 0.8
top_sets = []
for a, b in eps:
    g = T.loc[a:b, active]
    ex = (g.sub(g[US], axis=0)).sum().sort_values(ascending=False)
    top_sets.append(set(ex.index[:5]))
    print(f"\n== episode {a.date()}..{b.date()}: us−median {vs_med[a:b].sum()/1e3:+.0f}k, us {g[US].sum()/1e3:+.0f}k, median team {g.sum().median()/1e3:+.0f}k")
    print(f"   market: days full-buy wins {(mkt[a:b] > 0).mean():.2f}, persistence P(dir=dir(D-1)) {(mkt[a:b] == mkt.shift(1)[a:b]).mean():.2f}")
    s = side.loc[a:b]
    for tm in list(ex.index[:5]) + [US]:
        x = s[tm]
        print(f"   {tm[:28]:28s} excess vs us {ex.get(tm, 0)/1e3:+6.0f}k  mean side {x.mean():+.2f}  corr(side, today dir) {x.corr(mkt[a:b]):+.2f}"
              f"  corr(side, yday dir) {x.corr(mkt.shift(1)[a:b]):+.2f}")
print("\nteams in top-5 of >=3 episodes:", [t for t in set().union(*top_sets) if sum(t in s for s in top_sets) >= 3])

# whole sample: does a team's side follow yesterday (momentum) or fade it, and how does that do?
print("\n== whole sample, active teams: corr(side, yday dir), corr(side, today dir), total pnl")
st = pd.DataFrame({"yday": side.loc[:, active].corrwith(mkt.shift(1)), "today": side.loc[:, active].corrwith(mkt),
                   "pnl_k": T.loc[:, active].sum() / 1e3}).sort_values("pnl_k", ascending=False)
print(st.head(10).round(2).to_string()); print(st.loc[[US]].round(2).to_string())

# does anyone avoid drawdowns? per team: worst 30-day sum vs median, and # of 30-d windows below −100k
print("\n== top-12 teams by total: worst 30-day vs-median window and its dates; share of days in a 30-d window < −100k")
med = T.loc[:, active].median(axis=1)
out = []
for tm in T.loc[:, active].sum().sort_values(ascending=False).index[:12]:
    w = (T[tm] - med).rolling(30).sum()
    out.append({"team": tm[:24], "total_k": T[tm].sum() / 1e3, "worst30_k": w.min() / 1e3, "ends": w.idxmin().date(),
                "share_dd": (w < -100e3).mean(), "corr_us": T[tm].corr(T[US])})
print(pd.DataFrame(out).round(2).to_string(index=False))
