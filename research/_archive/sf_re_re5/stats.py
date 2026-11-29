import pandas as pd,numpy as np,glob,os,sys
o='research/sf_re_re5/out'; b=pd.read_csv(f'{o}/base_60.csv').set_index('day').pnl
print(f"{'variant':12s} {'total':>8s} {'Δ':>7s} {'t':>6s} {'Δ ex-top5':>9s} {'Δ23':>7s} {'Δ24':>7s}")
for f in sorted(glob.glob(f'{o}/*_60.csv')):
    v=os.path.basename(f)[:-7]; x=pd.read_csv(f).set_index('day').pnl; d=(x-b).dropna()
    ex=d.drop(d.sort_values().index[-5:]).sum()
    print(f"{v:12s} {x.sum()/1e6:8.3f} {d.sum()/1e3:7.0f} {d.mean()/d.std()*len(d)**.5 if d.std()>0 else 0:6.2f} {ex/1e3:9.0f} {d[d.index<'2024'].sum()/1e3:7.0f} {d[d.index>='2024'].sum()/1e3:7.0f}")
