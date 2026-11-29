"""Verify saved remote dev artifacts and compute the registered paired day-block intervals."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

START = np.datetime64("2025-08-29")


def read_arm(root, run_id):
    def read(folder):
        return json.loads((root/folder/(run_id+".json")).read_bytes())
    summary, artifact = read("summary"), read("artifacts")
    if summary["zone"] != "dev" or not summary["causality_checked"]:
        raise ValueError("Expected causality-checked dev evidence")
    return summary, artifact


def daily(artifact):
    error = (np.asarray(artifact["y_true"])-artifact["y_pred"]).reshape(-1,24)
    level = error.mean(axis=1)
    return np.column_stack([level**2, ((error-level[:,None])**2).mean(axis=1), (error**2).mean(axis=1)])


def review(root, ids):
    saved = [read_arm(root,i) for i in ids]
    summaries, arms = zip(*saved)
    native, off, muted = arms
    if not all(a["timestamps"]==native["timestamps"] and a["y_true"]==native["y_true"]
               and a["data_fingerprint"]==native["data_fingerprint"] for a in arms):
        raise ValueError("Mismatched artifacts")
    if native["y_pred"]!=off["y_pred"] or not summaries[1]["gate"]["identical"]:
        raise ValueError("Flag-off parity failed")
    days=np.array(native["period_ids"],dtype="datetime64[D]")
    hours=pd.to_datetime(native["timestamps"],utc=True)
    expected_hours=(days[:,None].astype("datetime64[h]")+np.arange(24)*np.timedelta64(1,"h")).ravel()
    if not np.array_equal(hours.tz_localize(None).to_numpy(dtype="datetime64[h]"),expected_hours):
        raise ValueError("Unexpected timestamps")
    base, treatment = daily(native), daily(muted)
    for item, arm in [(base,native),(treatment,muted)]:
        np.testing.assert_allclose(item[:,0]+item[:,1],item[:,2])
        np.testing.assert_allclose(item[:,1],arm["period_scores"])
    gain = treatment-base
    print("Native RMS / muted RMS, level, shape, total MW",np.sqrt(base.mean(0)),np.sqrt(treatment.mean(0)))
    print("Native gain is muted MSE minus native MSE. Columns are level, shape and total MW².")
    idx = np.asarray((days-START).astype(int)//29)
    rng=np.random.default_rng(20261129)
    totals=np.zeros((10000,3))
    for panel in range(3):
        select=idx==panel
        d, g = days[select], gain[select]
        print(d.min(),d.max(),"days",len(d),"mean gains",g.mean(axis=0))
        if len(d)<24:
            print("Coverage gate FAILED. Pooled intervals below describe available days only.")
        if len(d)<4:
            raise ValueError("Insufficient consecutive days for the registered bootstrap")
        possible=np.array([np.arange(i,i+4) for i in range(len(d)-3) if d[i+3]-d[i]==np.timedelta64(3,"D")])
        sampled=possible[rng.integers(len(possible),size=(10000,(len(d)+3)//4))].reshape(10000,-1)[:,:len(d)]
        totals+=g[sampled].sum(axis=1)
    print("Pooled native gain",gain.mean(0),"95% intervals",np.quantile(totals/len(days),[.025,.975],axis=0))
    print("Native gain ex top five per endpoint",np.sort(gain,axis=0)[:-5].mean(0))
    print("Days with positive native gain", (gain>0).sum(0))
    for k in ("above","below","steep_up","steep_down","above_steep","below_steep"):
        a,b=[s["extra_metrics"] for s in (summaries[0],summaries[2])]
        print(k,round(a[k+"_hours"]),round(a[k+"_days"]),"native shape gain",b[k+"_shape_MSE"]-a[k+"_shape_MSE"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("runs",type=Path)
    parser.add_argument("native_off_muted",nargs=3)
    args=parser.parse_args()
    review(args.runs,args.native_off_muted)
