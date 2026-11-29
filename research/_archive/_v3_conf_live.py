import json, pandas as pd, numpy as np
rows=[]
for l in open("runs/live/pnl.jsonl"):
    r=json.loads(l)
    if r.get("strategy")!="v2" or r.get("voided_by"): continue
    for h in r["hours"]:
        rows.append(dict(day=r["day"],rev=r.get("revision"),**h))
d=pd.DataFrame(rows); d=d.drop_duplicates(["day","hour"],keep="last")
d["sgn"]=np.where(d.side=="buy",1,-1); d["spread"]=d.realised-d.da
d["wrong"]=np.sign(d.spread)!=d.sgn
d["perfect"]=20*d.spread.abs()
f=d[d.filled>0]
print("days",d.day.nunique(),"hours",len(d),"filled",len(f),"pnl",round(d.pnl.sum()),"perfect",round(d.perfect.sum()))
print("wrong side all",d.wrong.mean().round(3),"filled",f.wrong.mean().round(3))
print(d.groupby("day").pnl.sum().round().to_string())
g=d.groupby("hour").agg(n=("pnl","size"),pnl=("pnl","sum"),wrong=("wrong","mean"),fill=("filled",lambda x:(x>0).mean()),
  sp=("spread","mean"),buy=("sgn",lambda x:(x>0).mean()))
print(g.round(2).to_string())
print(d.groupby("side").agg(n=("pnl","size"),pnl=("pnl","sum"),wrong=("wrong","mean")).round(2))
# margin of limit vs DA (post-gate, diagnostic): |price - da| for filled
f=f.assign(m=(f.price-f.da)*f.sgn)
f["mq"]=pd.qcut(f.m,4)
print(f.groupby("mq",observed=True).agg(n=("pnl","size"),pnl=("pnl","sum"),wrong=("wrong","mean")).round(2))
# block
d["blk"]=pd.cut(d.hour.astype(int),[-1,5,8,18,23],labels=["00-05","06-08","09-18","19-23"])
print(d.groupby("blk",observed=True).agg(n=("pnl","size"),pnl=("pnl","sum"),wrong=("wrong","mean"),perfect=("perfect","sum")).round(2))
print("\n--- t-stats")
for s in ("buy","sell"):
    x=d[d.side==s].groupby("day").pnl.sum(); print(s, "days",len(x),"mean/day",round(x.mean()),"t",round(x.mean()/x.std()*np.sqrt(len(x)),2))
night=d[(d.side=="sell")]
print("sell hours by hour:", night.groupby("hour").pnl.sum().round().to_dict())
x=d[d.side=="sell"]; print("sell spread mean",x.spread.mean().round(1),"sd",x.spread.std().round(1))
