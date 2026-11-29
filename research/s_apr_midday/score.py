import numpy as np, pandas as pd, sys
R = pd.read_parquet('reclear.parquet'); L = pd.read_parquet('fixlegs.parquet')
NAMES = ['F1', 'F2', 'F3']
def rcd(n, k):
    pn = lambda q, cp: q * (R.rt - k * (q - R.q_own) - cp)
    return (pn(R[n + '|q'], R[n + '|cp']) - pn(R['OWN|q'], R['OWN|cp'])).groupby(R.day).sum()
def prox(n, K, a, b):
    x = L[(L.day >= a) & (L.day <= b) & L.h.between(8, 15)].copy(); dq = np.clip(x.qa + x[n], -180, 180) - x.qa
    return (dq * x.s - K * dq * (x.qa + dq)).groupby(x.day).sum()
def st(x):
    x = x.dropna(); n = len(x); t = x.mean() / (x.std() / np.sqrt(n)) if x.std() > 0 else 0
    ex5 = x.drop(x.abs().nlargest(5).index).mean(); new = x.iloc[-60:].mean(); ms = x.groupby(x.index.str[:7]).sum()
    return dict(n=n, mean=round(x.mean()), t=round(t, 2), ex5=round(ex5), new60=round(new), worst=round(x.min()), months=''.join('+' if v > 0 else '-' for v in ms)), t
SU = {'su26': ('2026-04-01', '2026-09-30'), 'su27': ('2027-04-01', '2027-09-30')}
for n in NAMES:
    print(f'== {n}')
    for k in (0.02, 0.028):
        z = []
        for nm, (a, b) in SU.items():
            x = rcd(n, k); x = x[(x.index >= a) & (x.index <= b)]; s, t = st(x); z.append(t); print(f'  reclear k{k} {nm}', s)
        print(f'  combined z k{k}: {sum(z) / np.sqrt(2):.2f}')
    for K in (0.0195, 0.03):
        s, _ = st(prox(n, K, '2028-01-01', '2028-04-25')); print(f'  proxy K{K} 2028-01..04-25', s)
    s, _ = st(prox(n, 0.0195, '2028-04-01', '2028-04-25')); print('  proxy Apr28 only', s)
