"""Is trailing market-direction persistence (known before day t) predictive of our day-t result? Round-2 live, krejzac data."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
D = pd.DataFrame(json.loads((ROOT/'data/krejzac/overview_all.json').read_text())['daily']).set_index('day')
D.index = pd.to_datetime(D.index); D = D[D.settled_hours == 24]
s = np.sign(D.full_buy_eur)
agree = (s * s.shift(1))                                  # +1 if day t continued day t-1 direction
D['vs_med'] = D.our_pnl_eur - D.median_pnl_eur
for k in (5, 7, 10, 14):
    D[f'pers{k}'] = agree.shift(1).rolling(k).mean()      # uses days <= t-1 only
    x = D.dropna(subset=[f'pers{k}'])
    lo, hi = x[x[f'pers{k}'] <= 0], x[x[f'pers{k}'] > 0]
    def st(z, c): return f"{z[c].mean()/1e3:5.1f}k (t {z[c].mean()/z[c].std()*np.sqrt(len(z)):+.1f})"
    print(f"k={k:2d} persist<=0: n={len(lo):3d} ours {st(lo,'our_pnl_eur')} vs_med {st(lo,'vs_med')} next-day-continues {(agree.reindex(lo.index)>0).mean():.2f} | "
          f"persist>0: n={len(hi):3d} ours {st(hi,'our_pnl_eur')} vs_med {st(hi,'vs_med')} cont {(agree.reindex(hi.index)>0).mean():.2f}")
print('\ncurrent trailing persistence (as of latest day):', {k: round(D[f'pers{k}'].iloc[-1],2) for k in (5,7,10,14)})
print(D[['pers7','pers10']].tail(10).round(2).T.to_string())
