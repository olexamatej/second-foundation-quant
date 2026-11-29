import json,urllib.request,time
import numpy as np, pandas as pd
from pathlib import Path
C=Path("research/scripts/live_impact/cache_feeds")
def get(u):
    for _ in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"sf-audit/1"}),timeout=30))
        except Exception: time.sleep(1)
    return None
days=sorted(p.stem.split("_")[1] for p in C.glob("forecasts_*.json"))
sel=[d for d in days if d>="2026-02-10"]+[d for i,d in enumerate(days) if d<"2026-02-10" and i%5==0]
P=["forecaster_%d"%i for i in range(1,5)]; rows=[]; skipped=[]
for d in sel:
    r=get(f"https://sf.krejzac.cz/api/agent/v1/rounds?day={d}") or {}
    lst=r.get("rounds") or r.get("items") or []
    if not lst: skipped.append(d); continue
    brief=((get(f"https://sf.krejzac.cz/api/agent/v1/rounds/{lst[0]['round_id']}") or {}).get("brief")) or {}
    if not brief.get("outlook"): skipped.append(d); continue
    out=pd.DataFrame(brief["outlook"]); out["delivery_utc"]=pd.to_datetime(out["delivery_utc"],utc=True)
    fc=pd.DataFrame(json.loads((C/f"forecasts_{d}.json").read_text())["rows"])
    for c in ("create_date_utc","value_date_utc"): fc[c]=pd.to_datetime(fc[c],utc=True)
    gate=pd.Timestamp(d,tz="UTC")-pd.Timedelta(hours=12)
    fc["lead"]=((gate-fc["create_date_utc"])/pd.Timedelta(hours=1)).round().astype(int); fc["hour"]=fc["value_date_utc"].dt.floor("h")
    for tech in ("solar","wind","load"):
        for p in P:
            o=out.set_index("delivery_utc")[f"{tech}_{p}"]
            for lead in (1,9,17):
                g=fc[(fc.technology==tech)&(fc.forecaster==p)&(fc.lead==lead)].groupby("hour").value_mw.mean()
                x=pd.concat([o,g],axis=1,keys=["o","f"]).dropna()
                if len(x): rows.append(dict(day=d,tech=tech,p=p,lead=lead,n=len(x),mad=float((x.o-x.f).abs().mean()),match=float(((x.o-x.f).abs()<=0.1).mean())))
df=pd.DataFrame(rows); df["new"]=df.day>="2026-02-10"
print("audited",df.day.nunique(),"days (new",df[df.new].day.nunique(),", old",df[~df.new].day.nunique(),") | skipped (no captured brief)",len(skipped),"| new-skipped",sum(d>="2026-02-10" for d in skipped))
print(df.groupby(["new","lead"]).agg(match=("match","mean"),mad=("mad","mean")).round(3).to_string())
l1=df[df.lead==1]; print("(day,tech,provider) cells with every hour matching the l1 run within 0.1 MW: new",round((l1[l1.new].match==1).mean(),3),"old",round((l1[~l1.new].match==1).mean(),3))
print("l1 mismatching cells by tech: new",l1[l1.new&(l1.match<1)].groupby("tech").size().to_dict(),"old",l1[~l1.new&(l1.match<1)].groupby("tech").size().to_dict())
print("(no csv written; rerun to reproduce)")
