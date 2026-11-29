"""H5: time-varying coefficients on the residual r = spread − Ŝ via exponentially-forgotten ridge (RLS with forgetting
factor, ridge pulls toward δ=0, i.e. back to base Ŝ). Ŝ' = Ŝ + clip(δ_D · x_t, ±cap).
x = per-hour-block intercepts (5), Ŝ×block slopes (5), wind/inst, solar/inst, load z (history constants).
Gate-legal: δ_D uses only hours with delivery_start ≤ D−1 10:00 UTC (settled by the 11:00 cutoff before the 12:00 gate).
Writes s_adj per hour for every (hl, alpha) arm; prints hourly/daily corr, sign-hit, proxy PnL."""
import itertools, sys, numpy as np, pandas as pd
P = pd.read_parquet('research/sf60_h5/panel.parquet')
hst = P[P.src == 'hist']
LM, LS = hst.load.mean(), hst.load.std()
BL = np.array([0]*6 + [1]*2 + [2]*7 + [3]*5 + [4]*4)
def X(P):
    h = P.index.hour.to_numpy(); b = BL[h]; n = len(P)
    I = np.zeros((n, 5)); I[np.arange(n), b] = 1
    s = P.s_hat.to_numpy()[:, None] / 30.0
    return np.hstack([I, I * s, P[['wind', 'solar']].to_numpy(), ((P.load - LM) / LS).to_numpy()[:, None]])
def run(P, hl, alpha, cap=40.0):
    x = X(P); r = (P.spread - P.s_hat).to_numpy(); t = P.index
    days = t.floor('D'); ud = days.unique(); k = x.shape[1]
    lam = 0.5 ** (1 / hl)
    A = np.zeros((k, k)); bv = np.zeros(k); out = np.zeros(len(P)); D = np.zeros((len(ud), k))
    # order observations by time; for day D add obs with t <= D-1 10:00 not yet added
    ok = np.isfinite(r); pos = 0; n = len(P); cur = None
    for i, d in enumerate(ud):
        cutoff = d - pd.Timedelta(hours=14)  # D-1 10:00
        while pos < n and t[pos] <= cutoff:
            dd = days[pos]
            if dd != cur:  # decay once per new obs-day
                if cur is not None:
                    steps = (dd - cur).days; A *= lam ** steps; bv *= lam ** steps
                cur = dd
            if ok[pos]:
                A += np.outer(x[pos], x[pos]); bv += x[pos] * r[pos]
            pos += 1
        delta = np.linalg.solve(A + alpha * np.eye(k), bv); D[i] = delta
        m = days == d
        out[m] = np.clip(x[m] @ delta, -cap, cap)
    return pd.Series(P.s_hat.to_numpy() + out, index=t), pd.DataFrame(D, index=ud)
def proxy(s, sp):
    q = np.sign(s) * np.minimum(60, np.abs(s) / 0.039); return (q * sp - 0.02 * q * q).groupby(s.index.floor('D')).sum()
def stats(s, sp):
    ok = sp.notna(); s, sp = s[ok], sp[ok]
    d = s.index.floor('D'); ds, dp = s.groupby(d).mean(), sp.groupby(d).mean()
    return dict(hc=np.corrcoef(s, sp)[0, 1], hs=(np.sign(s) == np.sign(sp)).mean(), dc=np.corrcoef(ds, dp)[0, 1], dsh=(np.sign(ds) == np.sign(dp)).mean())
def tt(e): return e.mean() / (e.std() / np.sqrt(len(e)))
if __name__ == '__main__':
    # run on the concatenated stream (history warms the state into live, no live info used before its gate)
    rows = []; keep = {}
    for hl, al in itertools.product([5, 10, 20, 30, 45, 60], [10, 50, 200, 1000]):
        s, D = run(P, hl, al); keep[(hl, al)] = (s, D)
        for src in ('hist', 'live'):
            m = (P.src == src).to_numpy(); sp = P.spread[m]
            b = proxy(P.s_hat[m], sp.fillna(0)); a = proxy(s[m], sp.fillna(0)); e = a - b
            st = stats(s[m], sp)
            rows.append(dict(hl=hl, alpha=al, src=src, dk=e.sum()/1e3, t=tt(e), ex5=e.sort_values().iloc[:-5].sum()/1e3, **st))
    R = pd.DataFrame(rows)
    for src in ('hist', 'live'):
        m = (P.src == src).to_numpy(); print(src, 'BASE', {k: round(v, 3) for k, v in stats(P.s_hat[m], P.spread[m]).items()})
    pd.set_option('display.width', 200); print(R.round(3).to_string())
    R.to_csv('research/sf60_h5/grid.csv', index=False)
    import pickle; pickle.dump({k: v[0] for k, v in keep.items()}, open('/tmp/sfh5_arms.pkl', 'wb'))
