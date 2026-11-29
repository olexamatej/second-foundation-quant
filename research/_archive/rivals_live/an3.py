import numpy as np, pandas as pd
H = pd.read_pickle('research/rivals_live/data/H.pkl').sort_values('t').reset_index(drop=True)
H = H[H.day <= '2025-05-17']
piv = H.pivot(index='day', columns='h', values='s')
us = H.pivot(index='day', columns='h', values='us_pnl')
res = {}
# hour-profile momentum: sign of trailing N-day mean of that hour (gate-legal: up to D-2 full + D-1 0-11; use D-2 for safety => shift(2) and also shift(1))
for N in [1, 3, 7, 14, 28]:
    for sh in [1, 2]:
        m = piv.rolling(N, min_periods=1).mean().shift(sh)
        pnl = (20 * np.sign(m) * piv).sum(1)
        res[f'hmom N{N} sh{sh}'] = pnl
# day-level trailing mean sign, full side
for N in [1, 3, 7, 14]:
    m = piv.mean(1).rolling(N, min_periods=1).mean().shift(1)
    res[f'daymom N{N}'] = 20 * np.sign(m) * piv.sum(1)
R = pd.DataFrame(res); R['us'] = us.sum(1)
R['m'] = R.index.str[:7]
print((R.groupby('m').sum() / 1e3).round(0).T.to_string())
print('\ncorr with us'); print(R.drop(columns='m').corr()['us'].round(2).to_dict())
# blend: our position + hour momentum when agree? need our sign per hour
usmw = H.pivot(index='day', columns='h', values='us_mwh')
mom = np.sign(piv.rolling(14, min_periods=1).mean().shift(2))
agree = (np.sign(usmw) == mom)
print('\nour hourly pnl when agree vs disagree with hmom14(sh2), k:', round(us[agree].sum().sum()/1e3,1), round(us[~agree & usmw.notna()].sum().sum()/1e3,1),
      'frac agree', round(agree.values.mean(), 2))
# what if on disagree hours we flatten
print('hit when disagree: us', round((np.sign(usmw[~agree]) == np.sign(piv[~agree])).sum().sum() / (~agree & usmw.notna()).sum().sum(), 2))
# hourly breakdown last 40 days: our pnl by hour vs oracle by hour
last = sorted(piv.index)[-40:]
print('\nlast 40d our pnl by hour (k):', (us.loc[last].sum() / 1e3).round(1).to_dict())
print('last 40d mean spread by hour:', piv.loc[last].mean().round(1).to_dict())
