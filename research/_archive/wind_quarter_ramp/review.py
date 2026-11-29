"""Verify transferred native, off and on results and the earlier independent native control."""
import argparse

import numpy as np
from pathlib import Path

from research.wind_revision_value.review import read_arm


def verify(root, earlier_root, native_id, off_id, on_id):
    ref_id = "20261129T014908Z_dev_full_feed_native_wind_4e8dda"
    _, previous = read_arm(earlier_root,ref_id)
    baseline, off, on = [read_arm(root,rid) for rid in (native_id,off_id,on_id)]
    for key in ("timestamps","period_ids","y_true","y_pred"):
        if previous[key]!=baseline[1][key] or off[1][key]!=baseline[1][key]:
            raise ValueError("Native or flag-off mismatch in "+key)
    if not off[0]["gate"]["identical"] or on[0]["gate"]["baseline_run_id"]!=native_id:
        raise ValueError("Incorrect paired baseline")
    low = np.asarray(baseline[1]["hourly_results"]["gate_low"],dtype=bool)
    surprise = np.asarray(baseline[1]["hourly_results"]["surprise"],dtype=bool)
    if not np.all(~surprise|low):
        raise ValueError("Surprise mask outside gate-low hours")
    for summary,artifact in (baseline,off,on):
        for field in ("timestamps","y_true","hourly_results","data_fingerprint"):
            if artifact[field]!=baseline[1][field]:
                raise ValueError("Mismatched paired input in "+field)
        error = np.asarray(artifact["y_true"])-artifact["y_pred"]
        daily = ((error**2)*low).reshape(-1,24).mean(1)
        np.testing.assert_allclose(daily,artifact["period_scores"])
        metrics = summary["extra_metrics"]
        for label,mask in (("low",low),("surprise",surprise),("correct_low",low&~surprise)):
            assert metrics[label+"_hours"]==mask.sum()
            np.testing.assert_allclose(np.mean(error[mask]**2)**.5,metrics[label+"_RMSE_MW"],atol=1e-6)
    a,b = [np.asarray(x[1]["y_pred"]) for x in (baseline,on)]
    if not np.array_equal(a[~low],b[~low]):
        raise ValueError("Nonzero correction in gate-high hours")
    print("All saved hourly predictions verified.",len(a),"hours;",low.sum(),"gate-low;",surprise.sum(),"surprises.")
    print("Fingerprint",on[1]["data_fingerprint"])
    # Recover the train-residualized feature from the paired predictions. The saved
    # coefficient is rounded to six decimals, so these descriptive slopes are approximate.
    slope = on[0]["extra_metrics"]["train_slope"]
    x = (b-a)/slope
    residual = np.asarray(baseline[1]["y_true"])-a
    month = np.array(baseline[1]["period_ids"])
    for panel,start,stop in (("summer","2025-07-01","2025-08-28"),("winter","2025-12-01","2026-02-09"),
                             ("spring","2026-02-10","2026-04-24"),("pooled","2025-07-01","2026-04-24")):
        mask = np.repeat((month>=start)&(month<=stop),24)&low
        print("Diagnostic native residual MW per 1,000 MW quarter-hour signal",panel,
              1000*(x[mask]@residual[mask])/(x[mask]@x[mask]))

    for key,value in on[0]["extra_metrics"].items():
        print(key,baseline[0]["extra_metrics"][key],value)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("earlier_root",type=Path)
    parser.add_argument("ids",nargs=3)
    args = parser.parse_args()
    verify(args.root,args.earlier_root,*args.ids)
