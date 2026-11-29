"""Compare the current drawdown with the Sept-2025 one on krejzac overview daily (all teams)."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ov = json.loads((ROOT/'data/krejzac/overview_all.json').read_text())
D = pd.DataFrame(ov['daily']).set_index('day'); D.index = pd.to_datetime(D.index)
D['vs_med'] = D.our_pnl_eur - D.median_pnl_eur
D['mkt_dir'] = np.sign(D.full_buy_eur)                  # +1 = buying was right
D['our_dir'] = np.sign(D.our_net_mwh)
D['right_side'] = (D.mkt_dir * D.our_dir > 0).astype(float).where(D.our_dir != 0)
D['net_long'] = D.our_net_mwh
r = D[['our_pnl_eur','median_pnl_eur','vs_med']].rolling(19).sum()
print('worst 19d windows of us vs median (end day):'); print((r.vs_med.nsmallest(40)/1e3).round(0).groupby(lambda x: x.to_period('M')).head(1).head(6).to_string())
print('worst 19d our pnl:'); print((r.our_pnl_eur.nsmallest(60)/1e3).round(0).groupby(lambda x: x.to_period('M')).head(1).head(6).to_string())
def desc(a,b,lab):
    x = D.loc[a:b]
    print(f"\n== {lab} {a}..{b} n={len(x)}")
    print(f" ours {x.our_pnl_eur.sum()/1e3:.0f}k  median {x.median_pnl_eur.sum()/1e3:.0f}k  best/d {x.best_pnl_eur.mean()/1e3:.1f}k  rank/d {x.our_day_rank.mean():.1f}")
    print(f" market buy-right days {(x.mkt_dir>0).mean():.2f}  mean full_buy/d {x.full_buy_eur.mean()/1e3:.1f}k  our net mwh/d {x.our_net_mwh.mean():.0f}  gross {x.our_gross_mwh.mean():.0f}")
    print(f" right-side days {x.right_side.mean():.2f}  short days {(x.our_dir<0).mean():.2f} long days {(x.our_dir>0).mean():.2f}")
    print(f" corr(our_net, full_buy) {x.our_net_mwh.corr(x.full_buy_eur):.2f}   regimes {x.regime.value_counts().to_dict()}")
    print(f" drivers {x.dominant_driver.value_counts().head(4).to_dict()}")
    return x
desc('2025-08-25','2025-10-05','SEPT')
for a,b in [('2025-08-01','2025-08-31'),('2025-09-01','2025-09-30'),('2025-10-01','2025-10-31')]: desc(a,b,'month')
desc('2026-05-14','2026-06-07','NOW')
desc('2026-04-01','2026-05-13','before NOW')
print(D.loc['2025-08-28':'2025-10-02',['our_pnl_eur','median_pnl_eur','full_buy_eur','our_net_mwh','our_day_rank','regime','dominant_driver']].round(0).to_string())

print('\n#### pattern check')
D['fb_lag1'] = D.full_buy_eur.shift(1)
def pat(a,b,lab):
    x = D.loc[a:b]
    ac = np.corrcoef(np.sign(x.full_buy_eur), np.sign(x.fb_lag1))[0,1]
    follow = np.corrcoef(x.our_net_mwh, x.fb_lag1)[0,1]
    print(f"{lab:10s} {a}..{b} n={len(x):3d} vs_med {x.vs_med.sum()/1e3:6.0f}k ours {x.our_pnl_eur.sum()/1e3:6.0f}k | mkt dir autocorr(lag1) {ac:+.2f} | our_net~yesterday mkt {follow:+.2f} | our_net~today mkt {x.our_net_mwh.corr(x.full_buy_eur):+.2f} | right-side {x.right_side.mean():.2f} | |full_buy|/d {x.full_buy_eur.abs().mean()/1e3:.0f}k")
pat('2025-08-08','2025-08-26','AUG-EP')
pat('2025-08-15','2025-09-02','AUG-EP2')
pat('2025-09-01','2025-10-31','SEP-OCT')
pat('2026-01-15','2026-02-09','FEB-EP')
pat('2026-05-10','2026-05-28','NOW-EP')
pat('2026-05-14','2026-06-07','NOW')
pat('2026-03-05','2026-05-09','GOOD')
pat('2025-01-01','2026-06-07','ALL')
