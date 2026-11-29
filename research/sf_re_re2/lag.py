"""Detection lag vs ex-post weekly level regime (wk_mean sign, |.|>5): days from regime start until detector sign matches; false-alarm = detector long/short while regime opposite."""
import sys, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from detect import D, feats
for s in ('hist', 'live'):
    d = D[D.src == s]; f = feats(d)
    tru = np.sign(d.wk_mean.where(d.wk_mean.abs() > 5, 0))
    for name in ['m_gate', 'ewm3+m', 'ewm7+m', 'ewm14+m', 'ewm20+m', 'ewm30+m', 'streak']:
        sg = np.sign(f[name]); start = tru.ne(tru.shift()) & tru.ne(0)
        lags = []
        for t0 in tru.index[start]:
            seg = tru[t0:]; seg = seg[seg.eq(tru[t0]).cumprod().astype(bool)]
            hit = (sg[seg.index] == tru[t0]); lags.append(hit.values.argmax() if hit.any() else len(seg))
        fa = ((sg != 0) & (tru != 0) & (sg != tru)).sum() / (tru != 0).sum()
        print(f'{s} {name:8s} regimes={len(lags)} med_lag={np.median(lags):.1f}d mean_lag={np.mean(lags):.1f}d wrong_sign_rate={fa:.2f}')
