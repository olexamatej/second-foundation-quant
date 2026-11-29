"""D. Robustness for the surviving overlays + leader template attribution."""
import numpy as np, pandas as pd, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overlay as O     # reuses H, d, run (prints its tables first)
d, H = O.d, O.H
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 40)
def T(s):
    s = s.dropna(); return s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if len(s) > 4 else np.nan
def ex5t(s):
    s = s.dropna().sort_values().iloc[:-5]; return T(s)
cands = ['da_dev_lin', 'da_chg_lin', 'mom7_lin', 'mom2_lin', 'static_short']
print('\n===== robustness =====')
rows = []
for c in cands:
    for Kx in (0.0087, 0.0195, 0.028):
        for Mdiv in (12, 6, 3):
            O.K = Kx
            q = H.copy(); f = O.C[c]().reindex(d.index).fillna(0.0); q['f'] = q.day.map(f)
            o = q.f * q.cap / Mdiv; o = np.clip(q.n + o, -q.cap, q.cap) - q.n
            q['dp'] = o * q.y - Kx * o * (q.n + o)
            r = q.groupby('day').agg(dp=('dp', 'sum'), era=('era', 'first'))
            h = r[r.era == 'hist'].dp; r2 = r[r.era == 'r2/60'].dp; r3 = r[r.era == 'r3/180'].dp
            r3x = r3[r3.index < '2027-03-01']
            rows.append(dict(cand=c, K=Kx, M=f'cap/{Mdiv}', h23=T(h[h.index < '2024']), h24=T(h[h.index >= '2024']),
                             r1=T(r[r.era == 'r1/20'].dp), r2_25=T(r2[r2.index < '2026']), r2_26=T(r2[r2.index >= '2026']),
                             r3=T(r3), r3_mean=r3.mean(), r3_noMar=T(r3x), r3_ex5_t=ex5t(r3), r3_ex5_sum=r3.sort_values().iloc[:-5].sum(),
                             hist_ex5_t=ex5t(h), r2_ex5_t=ex5t(r2)))
O.K = 0.0195
print(pd.DataFrame(rows).round(2).to_string())

print('\n===== corr of signal with our own day-mean position (r2, r3) =====')
nb = H.groupby('day').n.mean()
for s in ['da_dev', 'da_chg', 'mom7', 'mom2']:
    for era in ['r2/60', 'r3/180']:
        e = d[d.era == era]; m = e[s].notna()
        print(s, era, 'corr(sig, our nbar)=', round(np.corrcoef(e[s][m], nb.reindex(e.index)[m])[0, 1], 3),
              ' corr(sig,y)=', round(np.corrcoef(e[s][m], e.y[m])[0, 1], 3))

print('\n===== partial: y ~ sig + our nbar (r2, r3), OLS t =====')
for s in ['da_dev', 'da_chg']:
    for era in ['r2/60', 'r3/180']:
        e = d[d.era == era].copy(); e['nb'] = nb.reindex(e.index); e = e.dropna(subset=[s, 'nb'])
        X = np.column_stack([np.ones(len(e)), e[s], e.nb]); b, *_ = np.linalg.lstsq(X, e.y, rcond=None)
        res = e.y - X @ b; se = np.sqrt(np.diag(res @ res / (len(e) - 3) * np.linalg.inv(X.T @ X)))
        print(s, era, 'b_sig t=', round(b[1] / se[1], 2), ' b_nbar t=', round(b[2] / se[2], 2))

print('\n===== leader templates: corr(team pnl_d, template_d) and OLS share, template = sign(sig)*full_buy =====')
t = pd.read_parquet(f'{O.D}/teams.parquet'); dd = pd.read_parquet(f'{O.D}/days.parquet').set_index('day')
tm = {'short': -dd.full_buy}
for s in ['da_dev', 'da_chg', 'mom7', 'mom2', 'mom30']:
    tm[s] = np.sign(d[s].reindex(dd.index)) * dd.full_buy
teams = ['Mixstars', 'Shift Happens', 'Meow', 'qs595', 'Pastikari', 'Els Quantre Fantàstics', 'fritezovane opice', 'Gaians', 'bahnaci.cz']
for era, cap in [('r2/60', 60), ('r3/180', 180)]:
    rows = []
    days = dd.index[(dd.cap == cap) & (dd.index >= '2025-11-01')]
    for team in teams:
        g = t[(t.team == team)].set_index('day').pnl.reindex(days)
        r = dict(team=team, pnl_k=g.sum() / 1e3)
        for k, v in tm.items():
            v = v.reindex(days); m = g.notna() & v.notna()
            r[k] = np.corrcoef(g[m], v[m])[0, 1]
        rows.append(r)
    tot = {k: v.reindex(days).sum() / 1e3 for k, v in tm.items()}
    print(era, 'template full-cap totals k:', {k: round(v) for k, v in tot.items()})
    print(pd.DataFrame(rows).set_index('team').round(3).to_string())
