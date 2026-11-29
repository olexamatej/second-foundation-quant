"""Check matched remote artifacts and the registered paired-day uncertainty interval."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.wind_revision_value.review import read_arm


def review(root, ids, fixture=None):
    saved=[read_arm(root,rid) for rid in ids]
    summaries,arms=zip(*saved)
    native,off,on=arms
    if not all(a["timestamps"]==native["timestamps"] and a["y_true"]==native["y_true"]
               and a["data_fingerprint"]==native["data_fingerprint"] for a in arms):
        raise ValueError("Different labels or date pin")
    if native["y_pred"]!=off["y_pred"] or not summaries[1]["gate"]["identical"]:
        raise ValueError("Flag-off parity failed")
    metrics=summaries[2]["extra_metrics"]
    if metrics["max_inactive_shift_MW"]>1e-6 or metrics["active_days"]<10:
        raise ValueError("Exposure or inactive parity failed")
    days=pd.DatetimeIndex(native["period_ids"])
    if not days.equals(pd.date_range("2025-07-01","2025-08-28")):
        raise ValueError("Incomplete pinned test dates")
    losses=[]
    for arm in (native,on):
        errors=(np.asarray(arm["y_true"])-arm["y_pred"]).reshape(-1,24)
        loss=(errors**2).mean(1)
        np.testing.assert_allclose(loss,arm["period_scores"])
        losses.append(loss)
    gain=losses[0]-losses[1]
    rng=np.random.default_rng(20261201)
    starts=rng.integers(0,len(days)-3,size=(10000,(len(days)+3)//4))
    ix=(starts[:,:,None]+np.arange(4)).reshape(10000,-1)[:,:len(days)]
    print("Mean gain and paired 95% interval MW²",gain.mean(),np.quantile(gain[ix].mean(1),[.025,.975]))
    print("Ex-five-best gain",np.sort(gain)[:-5].mean(),"positive days",int((gain>0).sum()))
    for month in days.to_period("M").unique():
        mask=days.to_period("M")==month
        print(month,int(mask.sum()),"native/on RMSE",*[np.sqrt(loss[mask].mean()) for loss in losses],
              "gain MW²",gain[mask].mean())
    base=summaries[0]["extra_metrics"]
    for item in ("active","inactive","above","below","inside","active_above","active_below",
                 "active_inside","active_steep","active_above_steep"):
        print(item,int(metrics[item+"_hours"]),int(metrics[item+"_days"]),
              "gain MW²",base[item+"_MSE"]-metrics[item+"_MSE"])

    if fixture:
        # Post-gate interpretation only. Changes no coefficient or paired forecast.
        feeds = json.loads(fixture.read_bytes())["days"]
        errors = (np.asarray(native["y_true"])-native["y_pred"]).reshape(-1,24)
        grams, xy, xx = [], [], []
        for day, residual in zip(native["period_ids"], errors):
            feed = feeds[day]
            providers = np.column_stack([feed["late"][f"wind_forecaster_{i}"] for i in range(1,5)])
            blend = providers @ np.array([.664,.212,.054,.070])
            x = np.maximum(feed["previous_max"]-providers.max(axis=1),0)
            design = np.column_stack([x,blend-feed["previous"]["wind"],blend,np.ptp(providers,axis=1),residual])
            design -= design.mean(axis=0)
            grams.append(design.T @ design)
            xy.append(x @ residual)
            xx.append(x @ x)
        xy, xx = np.array(xy), np.array(xx)
        sampled = np.asarray(grams)[ix].sum(axis=1)
        partial = np.linalg.solve(sampled[:,:4,:4],sampled[:,:4,4:5])[:,0,0]
        print("Unadjusted test slope and exploratory interval",xy.sum()/xx.sum(),
              np.quantile(xy[ix].sum(1)/xx[ix].sum(1),[.025,.975]))
        print("Exploratory conditional slope interval",np.quantile(partial,[.025,.975]))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("runs",type=Path)
    parser.add_argument("ids",nargs=3)
    parser.add_argument("--fixture",type=Path)
    args=parser.parse_args()
    review(args.runs,args.ids,args.fixture)
