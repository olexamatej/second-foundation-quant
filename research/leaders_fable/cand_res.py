"""Candidates: trailing residual-component level (strict lag-2 legal: needs realised fundamentals of D-2 and older).
c_residual = spread - sum_k beta_k * err_k  ~ -k_real * (aggregate team net) + DA noise  -> persistent crowd footprint.
RESD_n_g : delta_h = g * mean over days D-(n+1)..D-2 of the DAY-MEAN residual, same for all 24 h (or hours in `hrs`).
RESH_n_g : delta_h = g * mean over the same days of residual in the SAME hour.
Increment over live our_net (NaN = flat), clip +-180, own impact K on the whole new position."""
import sys; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 400)
h, P = load()
R = wide(h, 'c_residual'); SP = wide(h, 'spread')
def stack(W):
    return W.stack(future_stack=True).reindex(pd.MultiIndex.from_frame(h[['day', 'hour']])).values
out = []
for n in [7, 14, 21, 30]:
    lvl = R.mean(axis=1).shift(2).rolling(n, min_periods=n).mean()
    hm = R.shift(2).rolling(n, min_periods=n).mean()
    slv = SP.mean(axis=1).shift(2).rolling(n, min_periods=n).mean()
    for g in [2, 5, 10]:
        D = pd.DataFrame(np.repeat(lvl.values[:, None], 24, 1), index=R.index, columns=R.columns) * g
        out.append(incr_table(h, np.nan_to_num(stack(D)), f'RESD_{n}_g{g}')[0])
        D6 = D.copy(); D6[list(range(6))] = 0
        out.append(incr_table(h, np.nan_to_num(stack(D6)), f'RESD_{n}_g{g}_h6-23')[0])
        out.append(incr_table(h, np.nan_to_num(stack(hm * g)), f'RESH_{n}_g{g}')[0])
        Dp = pd.DataFrame(np.repeat(slv.values[:, None], 24, 1), index=R.index, columns=R.columns) * g
        out.append(incr_table(h, np.nan_to_num(stack(Dp)), f'placebo_SPREADD_{n}_g{g}')[0])
T = pd.concat(out).round({'eur_d': 0, 't': 2, 'new60': 0, 'new60_t': 2, 'ex5': 0, 'worst': 0, 'H1': 0, 'H2': 0, 'run': 0, 'mean_abs_d': 1})
print(T.to_string(index=False))
T.to_csv('research/leaders_fable/out_cand_res.csv', index=False)
