"""Check the saved remote runs, date coverage and native prediction parity."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research.wind_revision_value.review import read_arm

IDS = ["20261129T014402Z_dev_full_feed_native_wind_7ff4c4","20261129T014402Z_dev_constant_wind_bias_a52361",
       "20261129T014453Z_dev_high_capacity_wind_13134d","20261129T014454Z_dev_high_capacity_wind_b0ab73"]
EARLIER = "20261129T013051Z_dev_full_feed_native_wind_4ec568"


def verify(root, previous_root, diagnostic_id):
    records = [read_arm(root,rid) for rid in IDS]
    native,bias,off,on = [artifact for _,artifact in records]
    for summary,artifact in records:
        for key in ("timestamps","y_true","data_fingerprint"):
            assert artifact[key]==native[key], key
        errors = np.asarray(artifact["y_true"])-artifact["y_pred"]
        np.testing.assert_allclose((errors**2).reshape(-1,24).mean(1),artifact["period_scores"])
        np.testing.assert_allclose(np.sqrt(np.mean(errors**2)),summary["extra_metrics"]["rmse_MW"])
    assert records[2][0]["gate"]["identical"] and off["y_pred"]==bias["y_pred"]
    assert pd.DatetimeIndex(native["period_ids"]).equals(pd.date_range("2026-02-10","2026-04-24"))
    _,earlier = read_arm(previous_root,EARLIER)
    summary,combined = read_arm(root,diagnostic_id)
    for key in ("period_ids","timestamps","y_true","y_pred"):
        assert earlier[key]+native[key]==combined[key], key
    raw_id = "20261129T014814Z_dev_raw_wind_DA_ae6623"
    da_bias_id = "20261129T014809Z_dev_unconditional_DA_bias_96d1b4"
    paired_id = "20261129T014908Z_dev_full_feed_native_wind_4e8dda"
    controls = [read_arm(root,rid)[1] for rid in (raw_id,da_bias_id)]
    paired_summary, paired = read_arm(root,paired_id)
    assert paired["y_pred"]==combined["y_pred"]
    assert np.ptp(controls[1]["y_pred"])==0 and not np.any(controls[0]["y_pred"])
    for arm in [*controls,paired]:
        for key in ("period_ids","timestamps","y_true","data_fingerprint"):
            assert combined[key]==arm[key], key
        losses = (np.asarray(arm["y_true"])-arm["y_pred"])**2
        np.testing.assert_allclose(losses.reshape(-1,24).mean(1),arm["period_scores"])
    print("Primary incumbent gate",paired_summary["gate"])
    for label,armslice in (("summer",slice(0,59)),("winter",slice(59,130)),("spring",slice(130,None)),("all",slice(None))):
        print(label,"RMSE raw, bias, native",*[np.sqrt(np.mean(a["period_scores"][armslice])) for a in [*controls,paired]])
    m = summary["extra_metrics"]
    for panel in ("summer","winter","spring"):
        def metric(key,field):
            return m[f"{panel}_{key}_{field}"]
        for field in ("hours","contribution_to_MSE_gain"):
            np.testing.assert_allclose(metric("all",field),sum(metric(key,field) for key in ("both","missed","false_alarm","neither")),atol=2e-6)
        print(panel)
        for key in ("open","real","both","missed","false_alarm","neither","all"):
            print(key,*(round(metric(key,field),2) for field in
                ("hours","days","DA_bias_MW","native_bias_MW","DA_RMSE_MW","native_RMSE_MW")))
        print("gate high 95% interval", metric("open","ci_low_MW"),metric("open","ci_high_MW"))
        print("real high 95% interval", metric("real","ci_low_MW"),metric("real","ci_high_MW"))
    print("Matched fingerprints",native["data_fingerprint"],combined["data_fingerprint"])


if __name__=="__main__":
    verify(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
