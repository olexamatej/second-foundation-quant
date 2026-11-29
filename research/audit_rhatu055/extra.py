import numpy as np, pandas as pd
exec(open('research/audit_rhatu055/analyze_fresh.py').read().split('print("=== VALIDATION")')[0])
k=.02
pre=R[R.day<"2026-11-23"]; r3=R[R.day>="2026-11-23"]
def full(n):  # Matyáš-style: pre-R3 at cap 180, R3 at 180
    return pd.concat([pnl(n+"@180",k,pre), pnl(n,k,r3)])
cur=full("CUR")
for n in ("UNI.55","UNI.75","UNI1.0"):
    s=full(n); dd=s-cur
    for nm,(a,b) in {"to 04-04 (his window ~)":("0","2027-04-05"),"to 06-12 (654d-like)":("0","2027-06-13"),"all 720":("0","9")}.items():
        x=dd[(dd.index>=a)&(dd.index<b)]; lv=s[(s.index>=a)&(s.index<b)]; cv=cur[(cur.index>=a)&(cur.index<b)]
        print(f"{n} @180-all {nm:24s} n{len(x)} UNI {lv.mean():+.0f} CUR {cv.mean():+.0f} Δ {x.mean():+.0f} t {x.mean()/x.std()*np.sqrt(len(x)):+.2f} ex5 {x.sort_values().iloc[:-5].mean():+.0f}")
def dd_(s): c=s.cumsum(); return (c-c.cummax()).min()
for n in ("CUR","UNI.55","UNI1.0"):
    for nm,(a,b) in {"R3a":("2026-11-23","2027-04-05"),"R3b":("2027-04-05","9")}.items():
        s=pnl(n,k); s=s[(s.index>=a)&(s.index<b)]
        print(f"{n:7s} {nm} mean {s.mean():+.0f} Sharpe(d) {s.mean()/s.std()*np.sqrt(365):.2f} maxDD {dd_(s)/1e3:.0f}k worst {s.min()/1e3:.0f}k")
