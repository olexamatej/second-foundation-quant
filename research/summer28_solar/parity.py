"""Parity: bot/solar_summer.shift_eur on synthetic briefs vs the research formula (pandas EWMA), summer 2027."""
import sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
from bot import solar_summer as ss
from bot.features import PROVIDERS, DA_WEIGHTS
L = pd.read_parquet(sys.argv[1]).sort_values('t')
L = L[(L.t >= '2027-03-01') & (L.t < '2027-09-01')].copy()
L['h'] = L.t.dt.hour; L['dd'] = L.t.dt.strftime('%Y-%m-%d')
P = L[[f'solar_p{i}' for i in range(1, 5)]].to_numpy(float)
L['dav'] = P @ np.asarray(DA_WEIGHTS['solar']); L['shat'] = (P - L[['dav']].to_numpy()) @ ss.PROV_BETA
ew = lambda s: s.shift(1).ewm(halflife=5, min_periods=7).mean()
L['dav_ew'] = L.groupby('h').dav.transform(ew); L['shat_ew'] = L.groupby('h').shat.transform(ew)
ref = np.clip(ss.COEF_ANOM * (L.dav - L.dav_ew) + ss.COEF_PROV * (L.shat - L.shat_ew), -15, 15)
ok = L.t.dt.month.isin(list(ss.MONTHS)) & L.h.isin(list(ss.HOURS)) & (L.dav > ss.MIN_DAV)
L['ref'] = np.where(ok, ref, 0.0)
ss.HIST_LOG = Path(tempfile.mkdtemp()) / 'h.json'; ss.DB = Path('/nonexistent')
got = []
for day, g in L.groupby('dd', sort=True):
    rows = [{'delivery_utc': t.isoformat(), **{f'solar_{p}': float(v) for p, v in zip(PROVIDERS, r)}}
            for t, r in zip(g.t, g[[f'solar_p{i}' for i in range(1, 5)]].to_numpy(float))]
    got.append(ss.shift_eur({'delivery_day': day, 'outlook': rows}, list(g.t), store=True, gain=1.0))
L['got'] = np.concatenate(got)
m = L.t >= '2027-05-01'
diff = (L.got - L.ref)[m]
print('PROVIDERS', PROVIDERS)
print(f'hours {m.sum()} nonzero ref {int((L.ref[m]!=0).sum())} nonzero got {int((L.got[m]!=0).sum())}')
print(f'max|diff| {diff.abs().max():.4f} EUR, corr {np.corrcoef(L.got[m], L.ref[m])[0,1]:.5f}, sd ref {L.ref[m].std():.2f} EUR')
