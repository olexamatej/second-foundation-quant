"""H2: forecast-revision and provider-disagreement features vs residual of our Ŝ (history panel, hourly).
Runs (lead before 12:00 D-1 gate): l17 = D-2 19:00, l9 = D-1 03:00, l1 = D-1 11:00 (= outlook). All gate-legal.
Ŝ already contains <tech>_rev = DA-blend(l1) - DA-blend(l9). New: rev17 (l1 - l17), rev_9_17 (l9 - l17), provider-mean revs,
disagreement (std across 4 providers of l1), per tech scaled by installed (solar/wind) or level (load)."""
import glob, sys, numpy as np, pandas as pd
sys.path.insert(0, '.')
from bot.features import forecast_runs_hourly, DA_WEIGHTS, PROVIDERS
H = 'data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
ld = lambda k: pd.concat(pd.read_parquet(f) for f in sorted(glob.glob(f'{H}/{k}/*.parquet')))
R = forecast_runs_hourly(ld('forecasts'))
o = ld('outlook_hourly').drop_duplicates('delivery_utc').set_index('delivery_utc')
p = ld('prices_hourly').set_index('delivery_utc')
print(p.columns.tolist())
sc = [c for c in p.columns if 'spread' in c]
spread = p[sc[0]] if sc else p[[c for c in p.columns if 'settle' in c][0]] - p[[c for c in p.columns if 'day_ahead' in c][0]]
r = pd.concat(pd.read_parquet(f) for f in glob.glob('runs/research/sizing/rec_*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').s_hat
df = pd.DataFrame({'spread': spread, 's_hat': r}).join(R, how='inner')
X = pd.DataFrame(index=df.index)
for t in ('solar', 'wind', 'load'):
    scale = o[f'{t}_installed_mw'].reindex(df.index) if t != 'load' else o[[f'load_{q}' for q in PROVIDERS]].mean(1).reindex(df.index)
    blend = lambda L: sum(w * df[f'{t}_{q}_l{L}'] for w, q in zip(DA_WEIGHTS[t], PROVIDERS))
    mean = lambda L: sum(df[f'{t}_{q}_l{L}'] for q in PROVIDERS) / 4
    X[f'{t}_rev9'] = (blend(1) - blend(9)) / scale          # already in model (sanity)
    X[f'{t}_rev17'] = (blend(1) - blend(17)) / scale
    X[f'{t}_rev9_17'] = (blend(9) - blend(17)) / scale
    X[f'{t}_mrev17'] = (mean(1) - mean(17)) / scale
    X[f'{t}_dis'] = df[[f'{t}_{q}_l1' for q in PROVIDERS]].std(1) / scale
    X[f'{t}_disrev'] = pd.concat([(df[f'{t}_{q}_l1'] - df[f'{t}_{q}_l17']) for q in PROVIDERS], axis=1).std(1) / scale
X['net_rev17'] = X.load_rev17 * 0 + (X.wind_rev17 + X.solar_rev17)  # renewables up -> lower price
X['dis_tot'] = X.wind_dis + X.solar_dis + X.load_dis
X['spread'] = df.spread; X['s_hat'] = df.s_hat; X['res'] = df.spread - df.s_hat
X.to_parquet('research/sf60_h2/panel_hist.parquet')
X = X.dropna(subset=['res', 's_hat'])
print('n hours', len(X), X.index.min(), X.index.max())
print('base corr(s_hat,spread) %.3f sign-hit %.3f' % (X.s_hat.corr(X.spread), (np.sign(X.s_hat) == np.sign(X.spread)).mean()))
D = X.groupby(X.index.floor('D')).mean()
for c in [c for c in X.columns if c not in ('spread', 's_hat', 'res')]:
    print(f'{c:16s} h corr(res) {X[c].corr(X.res):+.3f} corr(spr) {X[c].corr(X.spread):+.3f} | d corr(res) {D[c].corr(D.res):+.3f}')
# disagreement as uncertainty: |res| and sign-hit by tercile
for c in ('dis_tot', 'wind_dis', 'wind_disrev'):
    q = pd.qcut(X[c], 3, labels=['lo', 'mid', 'hi'])
    g = X.groupby(q, observed=True)
    print(c, 'abs res', g.res.apply(lambda s: s.abs().mean()).round(1).to_dict(),
          'hit', g.apply(lambda s: (np.sign(s.s_hat) == np.sign(s.spread)).mean()).round(3).to_dict(),
          'slope spr~shat', g.apply(lambda s: np.polyfit(s.s_hat, s.spread, 1)[0]).round(2).to_dict())
