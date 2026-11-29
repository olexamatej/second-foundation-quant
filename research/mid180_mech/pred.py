"""Gate-legal predictors of the intraday shape (y_h - day mean) and proxy test of q_h += c * pred_h as an INCREMENT
over the live book. Live book proxy (bot/strategy.py at 9b3d97f, read only):
  q = clip(0.025*S_hat/0.039 + 2*shape14_h + 20*z_jump*w(h), +-cap); hours 00-05 -> 0; hours 10-13: q>0 -> 0 (BUY_OFF).
  shape14_h = mean over the 14 previous rows ending D-2 of (y_h - daymean). z_jump = (mean_i wind_i(D 00) - wind_i(D-1 23) - 300)/2300,
  w = 1 (h<12), 0.5 (12-17), 0. New book = same with c*pred_h added to the tilt (so BUY_OFF/night rules apply to it too).
PnL_d = sum_h q*y - K*q^2 (K own impact per MW, 0.0195; 0.03 sensitivity); increment = new - live.
Days: r2 (60 MW) and r3 (180 MW) where our gate S_hat exists (r3 to 2027-04-04).
Predictors (all info <= gate; realised data lag >= 2 rows):
  sh28     trailing 28-row shape of y (longer window)
  res14    trailing 14-row shape of the residual component (crowd/price-pressure part only)
  sol14    trailing 14-row shape of the solar component (persistent solar DA-view bias)
  fund14   trailing 14-row shape of wind+solar+load+thermal components
  -shat    minus our own S_hat shape at D (field holds ~19-34 MW per EUR of S_hat -> crowd proxy), hours 06-23
  -shat_mid same, hours 09-14 only
  solreg   rolling 28-row OLS slope of y_dv on solar_fc_dv (GW), lag 2, times solar_fc_dv at D (adaptive solar tilt)
  ridge    rolling 28-row ridge of y_dv on [shape14, solar_dv, wind_dv, load_dv, shat_dv], lag 2, fitted at D
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import get

P = get()
P = P[P.day <= '2027-04-13'].copy()
days = sorted(P.day.unique())
piv = lambda c: P.pivot(index='day', columns='h', values=c).reindex(days)
Y = piv('y'); DV = Y.sub(Y.mean(1), axis=0)
C = {k: piv('c_' + k) for k in ('wind', 'solar', 'load', 'thermal', 'residual')}
Cdv = {k: v.sub(v.mean(1), axis=0) for k, v in C.items()}
SH = piv('s_hat'); SHdv = SH.sub(SH.mean(1), axis=0)
SOL = piv('solar_fc') / 1000; SOLdv = SOL.sub(SOL.mean(1), axis=0)
WIN = piv('wind_fc') / 1000; WINdv = WIN.sub(WIN.mean(1), axis=0)
LOA = piv('load_fc') / 1000; LOAdv = LOA.sub(LOA.mean(1), axis=0)
CAP = P.groupby('day').cap.first().reindex(days).values[:, None]
H = np.arange(24)[None, :]


def trail(X, n):
    return X.shift(2).rolling(n, min_periods=max(5, n // 2)).mean()


# wind jump z (gate-known: D's brief hour 00 vs D-1's brief hour 23)
WF = piv('wind_fc')
jz = ((WF[0] - WF[23].shift(1)) - 300) / 2300
jz = jz.where(pd.Series(pd.to_datetime(days), index=days).diff().dt.days == 1).fillna(0).values[:, None]
w = np.where(H < 12, 1.0, np.where(H < 18, 0.5, 0.0))
sh14 = trail(DV, 14).fillna(0).values
base_tilt = 2 * sh14 + 20 * jz * w
S0 = SH.values


def book(tilt):
    q = np.clip(0.025 * S0 / 0.039 + tilt, -CAP, CAP)
    q = np.where(H < 6, 0.0, q)
    q = np.where((H >= 10) & (H <= 13) & (q > 0), 0.0, q)
    return q


def pnl(q, K):
    return np.nansum(q * Y.values - K * q * q, 1)


ok_day = SH.notna().all(1).values
q_live = book(base_tilt)


def rolling_fit(feats, n=28, ridge=0.0):
    """feats: list of DataFrames (day x h). Fit y_dv ~ feats on rows [i-n-1, i-2], predict row i. No intercept."""
    F = np.stack([f.values for f in feats], -1)  # d,h,k
    yv = DV.values; out = np.zeros_like(yv)
    for i in range(len(days)):
        lo, hi = max(0, i - n - 1), i - 1  # rows < i-1 => last used row i-2
        if hi - lo < 10: continue
        X = F[lo:hi].reshape(-1, F.shape[-1]); yy = yv[lo:hi].reshape(-1)
        m = np.isfinite(X).all(1) & np.isfinite(yy)
        if m.sum() < 100: continue
        X, yy = X[m], yy[m]
        sd = X.std(0) + 1e-9
        b = np.linalg.solve((X / sd).T @ (X / sd) + ridge * len(yy) * np.eye(X.shape[1]), (X / sd).T @ yy) / sd
        out[i] = np.nan_to_num(F[i] @ b)
    return out


def sh14_fit():  # shape14 as a feature panel (already lagged)
    return pd.DataFrame(sh14, index=days)


PRED = {
    'sh14(dup of live)': sh14,
    'sh28': trail(DV, 28).fillna(0).values,
    'res14': trail(Cdv['residual'], 14).fillna(0).values,
    'sol14': trail(Cdv['solar'], 14).fillna(0).values,
    'fund14': trail(sum(Cdv[k] for k in ('wind', 'solar', 'load', 'thermal')), 14).fillna(0).values,
    '-shat': np.where(H >= 6, -np.nan_to_num(SHdv.values), 0.0),
    '-shat_mid': np.where((H >= 9) & (H <= 14), -np.nan_to_num(SHdv.values), 0.0),
    'solreg': rolling_fit([SOLdv]),
    'ridge': rolling_fit([sh14_fit(), SOLdv, WINdv, LOAdv, SHdv.fillna(0)], ridge=0.05),
}


def per(d): return 'r3' if d >= '2026-11-23' else 'r2'


def tt(x): x = x[np.isfinite(x)]; return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan


rows = []
if __name__ == '__main__':
    pd.set_option('display.width', 250)
    dd = np.array(days); r3 = np.array([per(d) == 'r3' for d in days]); r2 = ~r3
    print('Out-of-sample corr(pred_h, y_dv_h) over hours 06-23 (and 09-14) by round; slope = EUR/MWh per unit pred')
    for k, X in PRED.items():
        out = []
        for nm, m in (('r2', r2), ('r3', r3)):
            for hs in ((6, 23), (9, 14)):
                a = X[m][:, hs[0]:hs[1] + 1].ravel(); b = DV.values[m][:, hs[0]:hs[1] + 1].ravel()
                g = np.isfinite(a) & np.isfinite(b) & (a != 0)
                out.append(f'{nm} {hs[0]:02d}-{hs[1]:02d} r={np.corrcoef(a[g], b[g])[0, 1]:+.3f}')
        print(f'{k:18s} ' + '  '.join(out))
    print('\nIncrement over live book, EUR/day (t), days with S_hat. c = MW per unit pred (EUR/MWh for shape-type preds).')
    hdr = f"{'cand':26s} {'K':>5s} {'r2':>13s} {'r3':>13s} {'r3 ex5':>7s} {'z':>5s} {'r3 H1':>7s} {'r3 H2':>7s}  months r3"
    print(hdr)
    r3days = dd[r3 & ok_day]; half = r3days[len(r3days) // 2]
    for k, X in PRED.items():
        for c in ((1, 2, 4) if k not in ('solreg', 'ridge') else (2, 4, 8)):
            for K in (0.0195, 0.03):
                inc = pnl(book(base_tilt + c * X), K) - pnl(q_live, K)
                x2 = inc[r2 & ok_day]; x3 = inc[r3 & ok_day]
                t2, t3 = tt(x2), tt(x3)
                ex5 = np.sort(x3)[:-5].mean()
                s3 = pd.Series(x3, index=dd[r3 & ok_day])
                mon = s3.groupby(s3.index.str[:7]).mean()
                h1, h2 = s3[s3.index < half].mean(), s3[s3.index >= half].mean()
                z = (t2 + t3) / np.sqrt(2)
                if K == 0.0195 or c == 2:
                    print(f'{k + " c=" + str(c):26s} {K:5.4f} {x2.mean():+6.0f}({t2:+4.1f}) {x3.mean():+6.0f}({t3:+4.1f}) {ex5:+7.0f} {z:+5.2f} {h1:+7.0f} {h2:+7.0f}  '
                          + ' '.join(f'{m[5:]}:{v:+.0f}' for m, v in mon.items()))
                rows.append(dict(cand=k, c=c, K=K, r2=x2.mean(), t_r2=t2, r3=x3.mean(), t_r3=t3, ex5=ex5, z=z, h1=h1, h2=h2,
                                 months_pos=f'{(mon > 0).sum()}/{len(mon)}', **{'m' + m: v for m, v in mon.items()}))
    pd.DataFrame(rows).to_csv(os.path.join(os.path.dirname(__file__), 'out_pred.csv'), index=False)
    # live sanity: our proxy vs logged actual pnl in r3
    act = P.assign(pnl_us=P.q_us * P.y).groupby('day').pnl_us.sum().reindex(days).values
    m = r3 & ok_day
    print('\nlive proxy check r3: mean proxy book PnL', round(pnl(q_live, 0.0195)[m].mean()), ' actual (q_us*y)', round(np.nanmean(act[m])),
          ' corr', round(np.corrcoef(pnl(q_live, 0)[m], act[m])[0, 1], 2))
