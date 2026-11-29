"""Why r2 leaders are not r3 leaders: direction share of daily PnL variance and timing skill by era."""
import numpy as np, pandas as pd, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]; D = ROOT / "data/lead180_luck"
t = pd.read_csv(D / "team_day.csv"); dd = pd.read_csv(D / "days.csv").set_index("day")
P = t.pivot_table(index="day", columns="team", values="pnl")
for cap in [20, 60, 180]:
    idx = dd.index[(dd.cap == cap)].intersection(P.index); X = P.loc[idx]; fb = dd.loc[idx, "full_buy"]; ora = dd.loc[idx, "oracle"]
    r2 = X.apply(lambda s: s.corr(fb) ** 2)
    ex = X.sub(X.mean(axis=1), axis=0)
    # share of cross-sectional dispersion (excess vs field mean) explained by each team's FB beta
    resid = ex.apply(lambda s: s - np.polyfit(fb, s, 1)[0] * fb - np.polyfit(fb, s, 1)[1])
    share = 1 - (resid ** 2).sum().sum() / (ex ** 2).sum().sum()
    te = ex.mean() / (ex.std() / np.sqrt(len(ex)))
    print(f"cap {cap:3d}: days {len(idx)}, mean R2(team pnl~FB) {r2.mean():.2f}, FB-beta share of excess dispersion {share:.2f}, "
          f"median team daily sd {X.std().median()/cap:.0f} EUR/MW, field mean capture of oracle {X.mean(axis=1).sum()/ora.sum()*100:.1f}%, "
          f"best team capture {X.sum().max()/ora.sum()*100:.1f}%, var(t_excess) {te.var():.2f}")
