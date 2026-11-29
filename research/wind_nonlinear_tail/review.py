"""Paired physical and probability diagnostics from saved remote dev artifacts."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.wind_revision_value.review import read_arm


def review(root, ids, margin_id=None):
    saved = [read_arm(root, rid) for rid in ids]
    summaries, arms = zip(*saved)
    native, off, constant, on = arms
    if not all(a["timestamps"]==native["timestamps"] and a["y_true"]==native["y_true"] and
               a["data_fingerprint"]==native["data_fingerprint"] for a in arms):
        raise ValueError("Round or label mismatch")
    if native["y_pred"]!=off["y_pred"] or not summaries[1]["gate"]["identical"]:
        raise ValueError("Flag-off parity failed")
    period = pd.DatetimeIndex(native["period_ids"])
    if not period.equals(pd.date_range("2025-07-01","2025-08-28").append(pd.date_range("2025-12-01","2026-02-09"))):
        raise ValueError("Incorrect evaluation dates")
    loss = []
    for arm in (native,constant,on):
        e = (np.asarray(arm["y_true"])-arm["y_pred"]).reshape(-1,24)
        daily = (e**2).mean(1)
        np.testing.assert_allclose(daily,arm["period_scores"])
        loss.append(daily)
    audit = on["hourly_results"]
    y, p = np.array(audit["above"]), np.array(audit["probability"])
    p0 = summaries[-1]["extra_metrics"]["training_prevalence"]
    delta = np.column_stack((loss[0]-loss[2],loss[1]-loss[2],((y-p0)**2-(y-p)**2).reshape(-1,24).mean(1)))
    if margin_id:
        margin_summary, margin = read_arm(root, margin_id)
        for field in ("timestamps", "y_true", "y_pred", "data_fingerprint"):
            if margin[field] != native[field]:
                raise ValueError(f"Native margin mismatch in {field}")
        if not margin_summary["gate"]["identical"] or margin["hourly_results"]["above"] != audit["above"]:
            raise ValueError("Native margin parity failed")
        pm = np.asarray(margin["hourly_results"]["margin_probability"])
        margin_gain = ((y-pm)**2-(y-p)**2).reshape(-1,24).mean(1)
        delta = np.column_stack((delta,margin_gain))
        print("Margin metrics", {k:v for k,v in margin_summary["extra_metrics"].items() if "_margin_" in k})
    rng = np.random.default_rng(20261202)
    resampled = np.zeros((10000,delta.shape[1]))
    summer = period < "2025-09-01"
    for name, mask in (("summer",summer),("winter",~summer)):
        d = delta[mask]
        starts = rng.integers(0,len(d)-3,size=(10000,(len(d)+3)//4))
        idx = (starts[:,:,None]+np.arange(4)).reshape(10000,-1)[:,:len(d)]
        resampled += d[idx].sum(1)
        print(name,"RMSE native/constant/nonlinear",*[round(np.sqrt(x[mask].mean()),2) for x in loss],
              "gain vs native/constant, Brier gain",d.mean(0))
    print("pooled RMSE native/constant/nonlinear",*[np.sqrt(x.mean()) for x in loss])
    print("pooled gains",delta.mean(0),"95% paired intervals",np.quantile(resampled/len(period),[.025,.975],axis=0))
    print("ex-top-five gains",np.sort(delta,axis=0)[:-5].mean(0),"positive days",(delta>0).sum(0))
    print("fingerprint",native["data_fingerprint"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("runs",type=Path)
    parser.add_argument("native_off_constant_on",nargs=4)
    parser.add_argument("--margin")
    args=parser.parse_args()
    review(args.runs,args.native_off_constant_on,args.margin)
