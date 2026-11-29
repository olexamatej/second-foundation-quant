"""Pre-registered tweaks T1-T3 (PREREG.md) as increments over the re-simulated live legs. Usage: .venv/bin/python -I research/s_legs_audit/tweaks.py"""
import sys; sys.path.insert(0, 'research/s_legs_audit')
from legs import *
spring = np.isin(mo, [3, 4, 5]); summ = (mo >= 4) & (mo <= 9)
cfg = {'T1 shape7 Mar-May': legs(shp=np.where(spring, sh7, sh14)),
       'T2 adaptive z sd60': legs(z=za),
       'T3 shape7 Apr-Sep': legs(shp=np.where(summ, sh7, sh14))}
def tot(L, K): return pnl_legs(L, K).sum(axis=1)
def zt(x): return x.mean() / (x.std() / np.sqrt(len(x))) if x.std() > 0 else 0.0
for K in (0.0195, 0.03):
    base = tot(legs(), K)
    print(f'\n=== K={K} Δ vs live legs, k€/day (t)')
    for name, L in cfg.items():
        dv = tot(L, K) - base; se = pd.Series([season(d) for d in dv.index], dv.index)
        row = f'{name:20s}'
        for s_ in ('summer2026', 'summer2027', 'spring28', 'winter2026/27', 'winter2027/28'):
            x = dv[se == s_]; row += f' {s_}:{stat(x)}'
        ex5 = dv.drop(dv.abs().nlargest(5).index) if False else dv.drop(dv.nlargest(5).index)
        m = dv.groupby(dv.index.str[:7]).mean(); zz = [zt(dv[se == s_]) for s_ in ('summer2026', 'summer2027')]
        print(row); print(f'{"":20s} all {stat(dv)} ex-top5 {ex5.mean()/1e3:+.2f}k new60 {stat(dv.iloc[-60:])} worst {dv.min()/1e3:+.1f}k '
              f'months +{(m>0).sum()}/-{(m<0).sum()} combined-summer z {sum(zz)/np.sqrt(2):+.2f}')
        # month detail for affected months
        aff = m[[int(k[5:7]) in (3,4,5,6,7,8,9) for k in m.index]]
        print(f'{"":20s} months: ' + ' '.join(f'{k}:{v/1e3:+.1f}' for k, v in aff.items() if v != 0))
