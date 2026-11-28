"""Disagreement shrink: Ŝ' = Ŝ·m where dis_tot > rolling (trailing 60 d, gate-legal) 67th pct; same hourly proxy as sf60_a4 live_proxy.
q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q². History = rec_* Ŝ; live = VM-logged Ŝ (/tmp/sfa4_shat.jsonl) + rd_*.json outlook."""
import json, glob, warnings, numpy as np, pandas as pd
warnings.filterwarnings('ignore')
PV = [f'forecaster_{i}' for i in range(1, 5)]
def dis(o):
    t = 0
    for k in ('solar', 'wind', 'load'):
        sc = o[f'{k}_installed_mw'] if k != 'load' else o[[f'load_{p}' for p in PV]].mean(axis=1)
        t = t + o[[f'{k}_{p}' for p in PV]].std(axis=1) / sc
    return t
def live():
    o, s = {}, {}
    for f in sorted(glob.glob('/tmp/sfrefit/rd_*.json')):
        d = json.load(open(f))
        for r in d['outlook']: o[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r
        for r in d['market']:
            if r['realised_available']: s[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['spread_eur_mwh']
    o = pd.DataFrame(o).T
    o = o[[c for c in o.columns if 'forecaster' in c or 'installed' in c]].astype(float).sort_index()
    lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
    S = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
    return pd.DataFrame({'s_hat': S, 'spread': pd.Series(s), 'dis_tot': dis(o)}).dropna()
def hist():
    X = pd.read_parquet('research/sf60_h2/panel_hist.parquet'); return X[['s_hat', 'spread', 'dis_tot']].dropna()
def run(name, X):
    day = X.index.floor('D')
    dd = X.dis_tot.groupby(day).mean()
    thr = dd.shift(1).rolling(60, min_periods=20).quantile(0.67)   # trailing, D-1 back
    hi = (X.dis_tot.to_numpy() > thr.reindex(day).to_numpy())       # hour-level vs trailing daily-mean threshold
    print(f'{name}: n {len(X)} h, {day.nunique()} d; corr {X.s_hat.corr(X.spread):.3f} hit {(np.sign(X.s_hat)==np.sign(X.spread)).mean():.3f}; hi-dis share {hi.mean():.2f}')
    for lab, sel in (('hi', hi), ('lo', ~hi)):
        x = X[sel]; print(f'   {lab}: corr {x.s_hat.corr(x.spread):.3f} hit {(np.sign(x.s_hat)==np.sign(x.spread)).mean():.3f} slope {np.polyfit(x.s_hat, x.spread, 1)[0]:.2f}')
    def pnl(s):
        q = np.sign(s) * np.minimum(60, np.abs(s) / 0.039); return (q * X.spread - 0.02 * q * q).groupby(day).sum()
    B = pnl(X.s_hat)
    for m in (0.5, 0.75, 1.25):
        d = pnl(X.s_hat * np.where(hi, m, 1.0)) - B
        print(f'   m{m:.2f}: Δ {d.sum()/1e3:+7.1f}k t {d.mean()/(d.std()/np.sqrt(len(d))):+.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+.1f}k   (base {B.sum()/1e3:.0f}k)')
run('HIST', hist()); run('LIVE', live())
