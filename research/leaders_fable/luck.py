"""H0: are EQF / Meow distinguishable from the luckiest of 21 high-variance books? 300 r3 days."""
import sys; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 400)
h, P = load()
def tab(P):
    n = len(P); m = P.mean(); sd = P.std(ddof=1)
    ex = P.sub(P.mean(axis=1), axis=0)
    return pd.DataFrame({'eur_d': m.round(0), 'sd_k': (sd / 1e3).round(0), 't': (m / (sd / np.sqrt(n))).round(2),
                         't_excess': (ex.mean() / (ex.std(ddof=1) / np.sqrt(n))).round(2),
                         'ex5_d': P.apply(lambda c: c.sort_values().iloc[:-5].mean()).round(0),
                         'top5_share': P.apply(lambda c: c.sort_values().iloc[-5:].sum() / c.sum()).round(2),
                         'worst_k': (P.min() / 1e3).round(0)}).sort_values('eur_d', ascending=False)
for nm, lo, hi in [('all r3', '2026-11-23', '2027-09-18'), ('pre', '2026-11-23', '2027-05-14'), ('runaway', '2027-05-15', '2027-09-18'), ('runaway ex Sep', '2027-05-15', '2027-08-31'), ('Sep', '2027-09-01', '2027-09-18')]:
    T = tab(P.loc[lo:hi]); print(f'\n== {nm} (n={len(P.loc[lo:hi])}) var of t_excess across teams = {T.t_excess.var():.2f} (no-skill ~1)'); print(T.head(8).to_string()); print(T.loc[[US]].to_string(header=False))
# sign-flip null for the runaway window: P(max team total >= observed), keeping each team's daily |excess|
rng = np.random.default_rng(0)
W = P.loc['2027-05-15':'2027-09-18']; ex = W.sub(W.mean(axis=1), axis=0).values
obs = np.sort(ex.sum(0))[::-1]
sims = np.array([np.sort((ex * rng.choice([-1, 1], size=ex.shape)).sum(0))[::-1][:2] for _ in range(4000)])
print('\nrunaway excess totals top2 (k):', (obs[:2] / 1e3).round(0), ' null P(top1>=obs)', (sims[:, 0] >= obs[0]).mean(), ' P(top2>=obs2)', (sims[:, 1] >= obs[1]).mean())
print('persistence: Spearman of team mean PnL pre vs runaway:', round(P.loc[:'2027-05-14'].mean().corr(P.loc['2027-05-15':].mean(), method='spearman'), 2))
print('corr EQF vs Meow daily: pre', round(P.loc[:'2027-05-14', EQF].corr(P.loc[:'2027-05-14', MEOW]), 2), 'run', round(W[EQF].corr(W[MEOW]), 2))
