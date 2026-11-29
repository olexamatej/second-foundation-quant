import sys,warnings;warnings.filterwarnings('ignore');sys.path.insert(0,'.');from load import *
h=pd.read_parquet('/tmp/sfk/trs_hourly.parquet'); h=h[h.s.notna()].copy()
P=rivals(); mcm=P['Margin Call Me']; days=mcm[mcm!=0].index
kw,ks=-19.1,-19.5  # €/MWh per GW
for i in range(4):
    h[f'pw{i}']=kw*(h[f'wf{i}']-h.wd); h[f'ps{i}']=ks*(h[f'sf{i}']-h.sd)
h['pwm']=kw*(h[['wf0','wf1','wf2','wf3']].mean(axis=1)-h.wd); h['psm']=ks*(h[['sf0','sf1','sf2','sf3']].mean(axis=1)-h.sd)
h['ps_med']=ks*(h[['sf0','sf1','sf2','sf3']].median(axis=1)-h.sd); h['pw_med']=kw*(h[['wf0','wf1','wf2','wf3']].median(axis=1)-h.wd)
def ev(col,sub,lab):
    x=sub; u=(180*np.sign(x[col])*x.s).groupby(x.day).sum()
    t=u.mean()/u.std()*np.sqrt(len(u)); c=x[col].corr(x.s)
    return f'{lab:9s}{col:7s} corr_h {c:+.2f} 180sign €/d {u.mean()/1e3:+6.1f}k t {t:+.1f}'
for col in [f'pw{i}' for i in range(4)]+[f'ps{i}' for i in range(4)]+['pwm','psm','pw_med','ps_med']:
    print(ev(col,h[h.day>='2026-11-23'],'R3'),'|',ev(col,h[h.day<'2026-11-23'],'R2'),'|',ev(col,h[h.day.isin(days)],'MCMdays'))
# MCM daily corr with the provider-mean book
for col in ['pwm','psm','ps_med','pw_med']:
    x=h[h.day.isin(days)]; u=(180*np.sign(x[col])*x.s).groupby(x.day).sum()
    print(col,'corr w MCM daily %.2f'%u.corr(mcm[days]))
