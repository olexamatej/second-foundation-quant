"""sf_r8_li: do the leaders' lagged day stances predict day-D direction? Walk-forward, no look-ahead.
Usage: .venv/bin/python -I research/sf_r8_li/a.py /tmp/r8li/teams_all.json"""
import json, sys
import numpy as np, pandas as pd

d = json.load(open(sys.argv[1]))
us = d['our_team']['team_id']
rows = [r for r in d['daily'] if r.get('complete') and r['settled_hours'] == 24 and r.get('full_sell_eur')]
days = pd.to_datetime([r['day'] for r in rows])
fs = pd.Series([r['full_sell_eur'] for r in rows], index=days)
cap = pd.Series([r['cap_mw'] for r in rows], index=days)
P = pd.DataFrame([{k: v for k, v in (r['published_pnl_eur'] or {}).items() if k != us} for r in rows], index=days)
S = P.div(fs, axis=0).clip(-1.5, 1.5)            # stance proxy
names = {t['team_id']: t['team_name'] for t in d['teams']}
F = 18 / 24
DEV = 'dev' in sys.argv
y = fs * (60 / cap) * F                           # overlay PnL per unit signal, 60 MW, traded hours
idx = list(fs.index)
pos = {t: i for i, t in enumerate(idx)}
dsgn = np.sign(fs)


def signals(lag):
    out = {}
    for i in range(len(idx)):
        D = idx[i]
        X = D - pd.Timedelta(days=lag)
        known_end = D - pd.Timedelta(days=2)       # last complete day at gate (PnL), selection info
        if X not in pos:
            continue
        hist = P.loc[:known_end].iloc[-60:]
        if len(hist) < 20:
            continue
        top = hist.sum().sort_values(ascending=False)
        top5 = top.index[:5]
        r = {'TOP5': S.loc[X, top5].mean(), 'BEST': S.loc[X, top.index[0]], 'MKT': dsgn.loc[X]}
        # ORACLE: pairs (stance_Z, sign fs_{Z+lag}) with Z+lag <= known_end_for_fs (use D-lag as last full fs day)
        zs = [z for z in idx if z + pd.Timedelta(days=lag) <= X and z + pd.Timedelta(days=lag) in pos][-90:]
        if len(zs) >= 30:
            tgt = dsgn.loc[[z + pd.Timedelta(days=lag) for z in zs]].values
            c = S.loc[zs].apply(lambda col: np.corrcoef(col.fillna(0), tgt)[0, 1] if col.notna().sum() > 20 else np.nan)
            best = c.idxmax()
            r['ORACLE'] = S.loc[X, best]; r['oracle_team'] = names.get(best, best); r['oracle_c'] = c.max()
        r['best_team'] = names.get(top.index[0])
        out[D] = r
    return pd.DataFrame(out).T


def stat(p):
    p = p.dropna().astype(float)
    if len(p) < 5:
        return dict(n=len(p))
    t = p.mean() / p.std(ddof=1) * np.sqrt(len(p))
    ex5 = p.drop(p.nlargest(5).index).sum()
    m = p.groupby(p.index.to_period('M')).sum()
    return dict(n=len(p), mean=round(p.mean()), t=round(t, 2), ex5=round(ex5 / 1e3), mon=f"{(m > 0).sum()}+/{(m <= 0).sum()}-")


def report(lag):
    G = signals(lag)
    print(f"\n===== lag {lag} (stance of D-{lag}) =====")
    cut = pd.Timestamp('2026-01-01')
    ho = G.index[G.index >= cut]
    h1, h2 = ho[: len(ho) // 2], ho[len(ho) // 2:]
    print(f"dev {G.index[0].date()}..2025-12-31 | H1 {h1[0].date()}..{h1[-1].date()} | H2 {h2[0].date()}..{h2[-1].date()}")
    for s in ['TOP5', 'BEST', 'ORACLE', 'MKT']:
        sig = G[s].astype(float).clip(-1, 1)
        pnl = sig * y.reindex(G.index)
        hit = (np.sign(sig) == dsgn.reindex(G.index))[sig.abs() > 0]
        cr = np.corrcoef(sig.fillna(0), dsgn.reindex(G.index))[0, 1]
        line = [f"{s:6s} corr(sig,dirD) {cr:+.3f}"]
        for lab, ix in ([('dev', G.index[G.index < cut])] + ([] if DEV else [('H1', h1), ('H2', h2), ('60MW-all', G.index[cap.reindex(G.index) == 60])])):
            line.append(f"{lab}:{stat(pnl.loc[ix])}")
        print(' | '.join(line))
    # incremental over MKT on dev: regress dirD on TOP5 and MKT
    dv = G.index[G.index < cut]
    X = np.c_[np.ones(len(dv)), G.loc[dv, 'TOP5'].astype(float), G.loc[dv, 'MKT'].astype(float)]
    yy = (y.reindex(dv) / 1e3).values
    b, *_ = np.linalg.lstsq(X, yy, rcond=None)
    e = yy - X @ b
    se = np.sqrt(np.diag(np.linalg.inv(X.T @ X)) * e.var(ddof=3))
    print(f"dev reg fs_D(k€) ~ TOP5 + MKT: b={np.round(b,2)} t={np.round(b/se,2)}")
    print('ORACLE team picks (last 10):', G['oracle_team'].dropna().tail(10).value_counts().to_dict())
    print('ORACLE team freq all:', G['oracle_team'].value_counts().head(6).to_dict())
    return G


if __name__ == '__main__':
    print(f"days {len(idx)} complete; teams {P.shape[1]}; one-sided share {np.mean([r['regime'].startswith('one') for r in rows]):.2f}")
    print(f"autocorr sign(fs): lag2 {dsgn.autocorr(2):+.3f} lag3 {dsgn.autocorr(3):+.3f}")
    G2 = report(2); G3 = report(3)
    G3.to_csv('/tmp/r8li/sig_lag3.csv')
