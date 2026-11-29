import json, itertools, numpy as np, pandas as pd
rows={}
for line in itertools.chain(open("runs/live/pnl.jsonl"), open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")):
    try: r=json.loads(line)
    except Exception: continue
    if r.get("voided_by"): continue
    rows[r["day"]]=(r["strategy"], r["pnl_eur"], sum(abs(float(x.get("filled") or 0)) for x in r.get("hours") or []))
L=pd.DataFrame(rows, index=["strat","pnl","fillMW"]).T.sort_index(); L=L[L.index>="2027-06-18"]; L.pnl=L.pnl.astype(float); L.fillMW=L.fillMW.astype(float)
def dd(s): c=s.cumsum(); return (c-c.cummax()).min()
for s,g in L.groupby("strat", sort=False):
    print(f"{s:28s} {g.index.min()}..{g.index.max()} n{len(g)} mean {g.pnl.mean():+.0f} sd {g.pnl.std():.0f} maxDD {dd(g.pnl)/1e3:.0f}k worst {g.pnl.min()/1e3:.0f}k filled MW/day {g.fillMW.mean():.0f}")
g=L[(L.index>="2027-07-01")&(L.index<"2027-09-11")]; print("07-01..09-10 sum", round(g.pnl.sum()/1e3), "k, maxDD", round(dd(g.pnl)/1e3),"k; last10", round(g.pnl.tail(10).mean()))
R=pd.read_parquet("/tmp/audit2a9/h2h.parquet"); k=.02
p=lambda n,x: (x[n+"|q"]*(x.rt-k*(x[n+"|q"]-x.q_own)-x[n+"|cp"])).groupby(x.day).sum()
x=R[R.day>="2027-07-01"]
for n in ("OWN","CUR","U55","NEW"):
    s=p(n,x); print(n, "07-01..09-01 sim mean", round(s.mean()), "maxDD", round(dd(s)/1e3),"k", "last10", round(s.tail(10).mean()))
print(L[L.index>="2027-08-25"].to_string())
