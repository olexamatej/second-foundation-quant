import sys; sys.path.insert(0,'/tmp/diag_r0b'); sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np
from pathlib import Path
from bot import backtest as bt, strategy_v0 as v0
import variants as V
P=bt.load_prices(bt.newest_archive(Path('/home/dev/projects/personal/second-foundation-quant/data/history')))
res={}
for name,fn in [('v0',v0.decide),('v0_wkday',V.wkday_only),('v0_sameclass',V.same_class)]:
    d=bt.run(fn,P,'UTC',20,-500,1200,1,min_history_days=60); d['dow']=pd.to_datetime(d.day).dt.dayofweek; res[name]=d
    print(f'\n== {name} @20MW')
    for lab,sub in [('last30',d.tail(30)),('last60',d.tail(60)),('last90',d.tail(90)),('all',d)]:
        s=bt.summarize(sub); print(f"{lab:>7} total {s['total_pnl']:>9,.0f} /day {s['pnl_per_day']:>7.1f} ann {s['sharpe_ann']:+.2f} hit {s['hit_rate']} traded {s['traded_days']}/{s['days']}")
    print('  weekend pnl', round(d[d.dow>=5].pnl.sum()), 'weekday pnl', round(d[d.dow<5].pnl.sum()))
    print('  by month', d.groupby(d.day.str[:7]).pnl.sum().round(0).astype(int).to_dict())
d=res['v0']; print('\nv0 last 60d worst', d.tail(60).nsmallest(6,'pnl')[['day','pnl','n_orders']].values.tolist())
