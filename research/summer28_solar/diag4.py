import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all_sig.parquet'); D=D[D['round']!='arch']
D['hit']=np.sign(D.net)==np.sign(D.spread)
for lab,mask in [('S27 Apr-Sep',(D.y==2027)&D.summer),('W 27/28',((D.y==2027)&~D.summer)|((D.y==2028)&(D.m<=3))),('S26 Apr-Sep',(D.y==2026)&D.summer)]:
    g=D[mask].groupby('h').agg(pnl=('pnl','mean'),opnl=('opnl','mean'),spr=('spread','mean'),sprsd=('spread','std'),net=('net','mean'),absnet=('net',lambda s: s.abs().mean()),
        hit=('hit','mean'),serr=('serr','mean'),dav=('solar_dav','mean'),serr_sd=('serr','std'))
    g['pnl_x24']=g.pnl
    print('=====',lab); print(g.round(1).to_string())
