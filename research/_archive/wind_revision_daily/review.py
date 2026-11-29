"""Verify same-day parity and quantify uncertainty from the saved worker artifacts."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.wind_revision_value.review import read_arm


def review(root, ids):
    saved = [read_arm(root, rid) for rid in ids]
    summaries, arms = zip(*saved)
    base, off, mute = arms
    if not all(a["timestamps"] == base["timestamps"] and a["y_true"] == base["y_true"] and
               a["data_fingerprint"] == base["data_fingerprint"] for a in arms):
        raise ValueError("Cohort or label mismatch")
    if base["y_pred"] != off["y_pred"] or not summaries[1]["gate"]["identical"]:
        raise ValueError("Flag-off parity failed")
    prediction = np.array(base["y_pred"])
    change = (np.array(mute["y_pred"])-prediction).reshape(-1,24)
    if np.max(np.ptp(change,axis=1)) > 1e-6:
        raise ValueError("Hourly shape changed")
    losses = []
    for arm in (base,mute):
        e = (np.array(arm["y_true"])-arm["y_pred"]).reshape(-1,24).mean(1)
        np.testing.assert_allclose(e**2,arm["period_scores"])
        losses.append(e**2)
    gain = losses[0]-losses[1]
    dates = pd.DatetimeIndex(base["period_ids"])
    if not dates.equals(pd.date_range("2025-12-01","2026-02-09",freq="D")):
        raise ValueError("Unexpected scored days")
    rng = np.random.default_rng(20261130)
    starts = rng.integers(0,len(gain)-3,size=(10000,(len(gain)+3)//4))
    indexes = (starts[:,:,None]+np.arange(4)).reshape(10000,-1)[:,:len(gain)]
    print("Gain from removing daily mean in MW²",gain.mean(),"95% CI",np.quantile(gain[indexes].mean(1),[.025,.975]))
    print("Gain excluding treatment's five best days",np.sort(gain)[:-5].mean(),"positive days",int((gain>0).sum()))
    for month in dates.to_period("M").unique():
        mask=dates.to_period("M")==month
        print(month,int(mask.sum()),"native/muted RMS",*[np.sqrt(x[mask].mean()) for x in losses],"gain",gain[mask].mean())
    print("Maximum difference in hourly shape MW",np.ptp(change,axis=1).max())


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("runs",type=Path)
    parser.add_argument("ids",nargs=3)
    args=parser.parse_args()
    review(args.runs,args.ids)
