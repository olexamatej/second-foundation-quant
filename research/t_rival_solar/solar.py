# PRE-REGISTERED (written before results):
# C1 b7 : dq_h = clip(-12 MW/GW * b7 * w_h, ±60) ; b7 = lag-2 7d mean midday(08-15) solar err (GW); w_h = sd_h/max_h sd_h (sd_h>=0.3GW)
# C2 b3 : same with b3
# C3 sat: dq_h = +40*w_h if max midday sd >= 0.9 * trailing-30d max realised midday (lag2) else 0
# R2 (60MW) dq scaled /3; net clipped to cap. Linear proxy increment dq*s - K*dq*(q0+dq), K 0.0195/0.03. Placebo: signal circ-shift 61 days.
import sys,warnings;warnings.filterwarnings('ignore');sys.path.insert(0,'.');from load import *
h=pd.read_parquet('/tmp/sfk/trs_hourly.parquet'); h=h[h.s.notna()&h.q0.notna()].copy()
m=h[h.h.between(8,15)]; dm=m.groupby('day').agg(se=('se','mean'),sd=('sd','mean'),sr=('sr','max'),sdx=('sd','max'))
for w in [3,7,14]: dm[f'b{w}']=dm.se.rolling(w).mean().shift(2)
dm['rel']=(dm.se/dm.sd.clip(lower=0.5)); dm['rel7']=dm.rel.rolling(7).mean().shift(2)
dm['env']=dm.sdx/dm.sr.rolling(30,min_periods=10).max().shift(2); dm['sat']=(dm.env>=0.9).astype(float)
dm['mo']=dm.index.str[5:7].astype(int); spring=dm.mo.between(3,9)
print('== Q2 predictability of midday solar err (GW), lag>=2 ==')
def tt(x,y):
    x,y=x.align(y,join='inner'); ok=x.notna()&y.notna(); x,y=x[ok],y[ok]
    u=np.sign(x)*y; return f'corr {x.corr(y):+.2f} signhit {(np.sign(x)==np.sign(y)).mean():.2f} t {u.mean()/u.std()*np.sqrt(len(u)):+.1f} n{len(u)}'
for lab,sel in [('all',dm.index==dm.index),('Mar-Sep',spring),('R2',dm.index<'2026-11-23'),('R3',dm.index>='2026-11-23'),
                ('Mar-Sep26',spring&(dm.index.str[:4]=='2026')),('Mar-Sep27',spring&(dm.index.str[:4]=='2027')),('2028',dm.index>='2028-01-01')]:
    d=dm[sel]
    print(f'{lab:10s} b3 {tt(d.b3,d.se)} | b7 {tt(d.b7,d.se)} | b14 {tt(d.b14,d.se)} | rel7 {tt(d.rel7,d.se)} | sat mean err {d[d.sat==1].se.mean():+.2f} (n{int(d.sat.sum())}) vs {d[d.sat==0].se.mean():+.2f}')
print('month mean midday err GW:',dm.groupby('mo').se.mean().round(2).to_dict())
print('month mean midday spread:',m.groupby(m.day.str[5:7]).s.mean().round(1).to_dict())
# ---- increments
h=h.merge(dm[['b3','b7','env','sat','sdx']],left_on='day',right_index=True,how='left')
h['w']=np.where(h.sd>=0.3,h.sd/h.sdx.clip(lower=0.3),0)
h['cap_']=np.where(h.day<'2026-11-23',60,180); sc=h.cap_/180
def dq(sig,df):
    if sig=='C1': d=-12*df.b7*df.w
    if sig=='C2': d=-12*df.b3*df.w
    if sig=='C3': d=40*df.sat*df.w
    d=(d.fillna(0).clip(-60,60))*sc[df.index]
    return (df.q0+d).clip(-df.cap_,df.cap_)-df.q0
def report(lab,df,dqv,K):
    inc=dqv*df.s-K*dqv*(df.q0+dqv); u=inc.groupby(df.day).sum()
    r2=u[u.index<'2026-11-23']*3; r3=u[u.index>='2026-11-23']  # R2 scaled x3 to 180
    def st(x): return f'{x.mean():+7.0f} t{x.mean()/x.std()*np.sqrt(len(x)) if x.std()>0 else 0:+5.1f}'
    z=lambda x: x.mean()/x.std()*np.sqrt(len(x)) if x.std()>0 else 0
    zc=(z(r2)+z(r3))/np.sqrt(2)
    ex=r3.drop(r3.nlargest(5).index)
    mo=u.groupby(u.index.str[:7]).sum(); 
    sp=u[pd.Series(u.index.str[5:7].astype(int),index=u.index).between(3,9)]
    print(f'{lab:12s}K{K} R2x3 {st(r2)} | R3 {st(r3)} | new60 {st(r3.iloc[-60:])} | R3 ex5 {ex.mean():+6.0f} | worst {u.min():+7.0f} | MarSep {st(sp)} | mo+ {int((mo>0).sum())}/{len(mo)} | zc {zc:+.2f}')
for c in ['C1','C2','C3']:
    d=dq(c,h)
    for K in [0.0195,0.03]: report(c,h,d,K)
    # placebo: shift daily signal 61 days
    hp=h.copy(); 
    for col in ['b3','b7','sat']:
        mp=dm[col].shift(61); hp[col]=h.day.map(mp)
    report(c+'_placebo',hp,dq(c,hp),0.0195)
