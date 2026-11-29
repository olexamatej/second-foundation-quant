"""(1b) placebo for CP_G2 proxy; (2) rank game bootstrap; (3) hurt-EQF arithmetic."""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant/research/s_copy_leaders'); import legs as G
H=G.H; B=pd.read_pickle('books.pkl')
# placebo CP_G2 (best proxy), z over 3 eras, K 0.0195
def z3(leg):
    inc,_=G.proxy(leg,0.0195); ts=[]
    for lab,a,b in G.ERAS[:3]:
        x=inc.loc[a:b].dropna(); ts.append(x.mean()/x.std()*np.sqrt(len(x)))
    return sum(ts)/np.sqrt(3)
real=z3(G.leg_hourly(B['g2'])); pl=[z3(G.leg_hourly(G.books('g2',shift=k))) for k in range(5,61,9)]
print(f'(1) placebo CP_G2 real z {real:+.2f}; shifted z: {np.round(pl,2).tolist()}; share>=real {np.mean(np.array(pl)>=real):.2f}')
# (2) rank game: daily pairs from 2028-01-15..04-25 (current regime) and S27 (summer era)
P=G.P
q0=H.q0.fillna(0); s=H.s
mid=H.h.between(8,15)
def var_inc(kind):
    if kind=='as_is': return pd.Series(0.0,index=H.index)
    if kind.startswith('copyEQF'):
        f=float(kind.split('_')[1]); leg=G.leg_hourly(B['eqf'],f=f).fillna(0); dq=np.clip(q0+leg,-180,180)-q0
    if kind=='midcap90': dq=np.where(mid,np.clip(q0,-90,90),q0)-q0
    dq=pd.Series(dq,index=H.index)
    return dq*s-0.0195*dq*(q0+dq)
res=[]
rng=np.random.default_rng(0)
for era,a,b in [('2028-01-15..04-25','2028-01-15','2028-04-26'),('S27 Apr-Sep','2027-04-01','2027-09-19')]:
    for kind in ['as_is','copyEQF_0.25','copyEQF_0.5','copyEQF_1.0','midcap90']:
        inc=var_inc(kind).groupby(H.day).sum()
        dd=(P.us+inc.reindex(P.index).fillna(0)-P.eqf).loc[a:b].dropna()
        x=dd.values; n=len(x); N=150; blk=5; sims=np.empty(20000)
        for i in range(20000):
            st=rng.integers(0,n-blk,size=N//blk); sims[i]=x[(st[:,None]+np.arange(blk)).ravel()].sum()
        # also mean-zeroed version (pure variance effect, no edge assumption)
        xz=x-x.mean(); simz=np.array([xz[(rng.integers(0,n-blk,size=N//blk)[:,None]+np.arange(blk)).ravel()].sum() for _ in range(5000)])
        res.append(dict(era=era,cfg=kind,n=n,mean_d_k=round(x.mean()/1e3,1),sd_d_k=round(x.std()/1e3,1),corr_us_eqf=round(np.corrcoef(P.us.loc[a:b].reindex(dd.index)+inc.reindex(dd.index).fillna(0),P.eqf.reindex(dd.index))[0,1],2),
                        inc_k=round(inc.loc[a:b].mean()/1e3,2),P_ahead_150d=round((sims>0).mean(),3),P5_gap_M=round(np.percentile(sims,5)/1e6,2),P95_gap_M=round(np.percentile(sims,95)/1e6,2),sd150_M=round(simz.std()/1e6,2)))
R=pd.DataFrame(res); print(R.to_string(index=False)); R.to_csv('out_rank.csv',index=False)
# (3) hurt-EQF: trade against EQF inferred hours with x MW opposite; our cost and their loss per day
Be=B['eqf']; m=H[['day','h','b','q0']].copy(); ok=m.day.isin(Be.index)
qe=np.full(len(m),np.nan); qe[ok.values]=Be.reindex(m.day[ok]).values[np.arange(ok.sum()),m.b[ok].values]; m['qe']=qe
m=m[(m.day>='2028-02-01')]
print('\n(3) EQF inferred |q| mean 2028-02..04 MW:',round(np.nanmean(np.abs(m.qe)),1))
rows=[]
for K in (0.0195,0.03):
    for x in (30,60,90):
        # we push price against EQF: add dq = -x*sign(qe) (buy when they sell -> DA up -> their short worse? sign: they lose qe*dDA when long and DA rises)
        dq=np.clip(m.q0.fillna(0)+x*np.sign(m.qe.fillna(0)),-180,180)-m.q0.fillna(0)
        # our order of +dq moves DA by K*dq; EQF's pnl change = -qe*K*dq; ours = -K*dq*(q0+dq) plus dq*spread (unknown edge; assume 0 as hurt-only) 
        us_cost=(-K*dq*(m.q0.fillna(0)+dq)).groupby(m.day).sum()
        us_impact_on_own_book=(-K*dq*m.q0.fillna(0)).groupby(m.day).sum()
        eqf_loss=(-m.qe.fillna(0)*K*dq).groupby(m.day).sum()
        spread_term=(dq*H.s.loc[m.index]).groupby(m.day).sum()
        rows.append(dict(K=K,x_MW=x,mean_dq=round(np.abs(dq).mean(),1),us_impact_cost_k=round(us_cost.mean()/1e3,2),of_which_own_book_k=round(us_impact_on_own_book.mean()/1e3,2),
                         us_spread_term_k=round(spread_term.mean()/1e3,2),us_total_k=round((us_cost+spread_term).mean()/1e3,2),eqf_change_k=round(eqf_loss.mean()/1e3,2),net_gap_change_k=round((us_cost+spread_term-eqf_loss).mean()/1e3,2)))
R3=pd.DataFrame(rows); print(R3.to_string(index=False)); R3.to_csv('out_hurt.csv',index=False)
