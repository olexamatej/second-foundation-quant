import pandas as pd, numpy as np, glob
o='research/sf_re_re7/out/'; b=pd.read_csv(o+'base_60.csv').set_index('day').pnl
for f in sorted(glob.glob(o+'*_60.csv')):
    v=f.split('/')[-1][:-7]
    if v=='base': continue
    d=pd.read_csv(f).set_index('day').pnl-b
    t=d.mean()/d.std()*np.sqrt(len(d)); ex=d.sort_values().iloc[:-5].sum()
    print(f"{v:10s} n={len(d)} delta={d.sum()/1e3:6.0f}k t={t:5.2f} ex-top5={ex/1e3:6.0f}k H2-2023={d[d.index<'2024-01-01'].sum()/1e3:5.0f}k 2024={d[d.index>='2024-01-01'].sum()/1e3:5.0f}k")
print('base total',round(b.sum()/1e3),'k')
