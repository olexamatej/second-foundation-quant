import numpy as np, pandas as pd
pd.set_option('display.width',200)
h=pd.read_csv('/tmp/re7/hourly_ours.csv'); D=pd.read_csv('/tmp/re7/daily.csv',index_col=0)
blk=lambda x: '00-05' if x<6 else '06-10' if x<11 else '11-16' if x<17 else '17-19' if x<20 else '20-23'
h['blk']=h.h.map(blk); h['side']=np.where(h.pos>0.5,'long',np.where(h.pos<-0.5,'short','flat'))
h['hit']=(np.sign(h.pos)==np.sign(h.s)).where(h.side!='flat')
h['shit']=(np.sign(h.shat)==np.sign(h.s)).where(h.shat.notna())
h['ab']=pd.cut(h.shat.abs(),[0,3,6,10,15,25,1e9],labels=['<3','3-6','6-10','10-15','15-25','25+'])
h['dow']=pd.to_datetime(h.day).dt.day_name().str[:3]
h['fb_h']=60*h.s
def tab(g):
    nd=g.day.nunique()
    return pd.Series(dict(hours=len(g),pnl_k=g.pnl.sum()/1e3,per_day_k=g.pnl.sum()/1e3/max(nd,1),avg_pos=g.pos.mean(),hit=g.hit.mean(),shat_hit=g.shit.mean(),eur_per_mwh=g.pnl.sum()/max(g.pos.abs().sum(),1)))
for p,g in h.groupby('per'):
    print(f'===== {p}: days {g.day.nunique()}, shat coverage {g.shat.notna().mean():.2f}')
    for k in ['blk','side','ab','dow']:
        print(g.groupby(k,observed=True).apply(tab,include_groups=False).round(2))
# pos vs shat relation (B)
b=h[h.per=='B_nov-dec']
print('corr pos~shat B', b[['pos','shat']].corr().iloc[0,1].round(2))
print('B mean shat by blk', b.groupby('blk').shat.mean().round(2).to_dict(), 'mean s', b.groupby('blk').s.mean().round(2).to_dict())
a=h[h.per=='A_aug-oct']; print('A mean shat by blk', a.groupby('blk').shat.mean().round(2).to_dict())
# days driving
dd=h.groupby(['per','day']).agg(ours=('pnl','sum'),pos=('pos','mean'),fb=('fb_h','sum'),shat=('shat','mean'),s=('s','mean')).reset_index()
for p,g in dd.groupby('per'):
    g=g.sort_values('ours'); print(p,'worst'); print(g.head(8).round(1).to_string(index=False)); print('best'); print(g.tail(8).round(1).to_string(index=False))
    print(p,'top5 share: total',round(g.ours.sum()/1e3),'ex-top5',round(g.sort_values('ours').iloc[:-5].ours.sum()/1e3),'ex-bottom5',round(g.iloc[5:].ours.sum()/1e3))
    print(p,'beta ours~full_buy', round(np.polyfit(g.fb,g.ours,1)[0],3), 'corr', round(g[['fb','ours']].corr().iloc[0,1],2),' mean pos', round(g.pos.mean(),1))
