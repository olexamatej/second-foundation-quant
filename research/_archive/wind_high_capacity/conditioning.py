"""Descriptive conditioning on opening versus realised high wind across three pinned panels."""
import numpy as np
import pandas as pd

from sf_harness.problems.wind_high_capacity import TIME, Native, WindHighCapacity, fit_calibration, read_group

PANELS = (("summer","2025-07-01","2025-08-28",59), ("winter","2025-12-01","2026-02-09",71),
          ("spring","2026-02-10","2026-04-24",74))


class RawDA(Native):
    name = "raw_wind_DA"

    def fit_predict(self, split, params):
        return np.zeros(len(split.test_df))


class DABias(Native):
    name = "unconditional_DA_bias"

    def fit_predict(self, split, params):
        residual = split.train_df.actual - split.train_df.blend
        return np.full(len(split.test_df),residual.mean())


class WindConditioning(WindHighCapacity):
    name = "wind_capacity_conditioning"

    def test_rows(self, db, keys):
        rows = []
        for _,start,stop,count in PANELS:
            subset = [row for row in keys if start<=row[0]<=stop]
            if len(subset)!=count:
                raise ValueError("Panel coverage mismatch")
            rows.extend(read_group(db,subset))
        if len(rows)!=len(keys):
            raise ValueError("Unexpected dates")
        return rows

    def score(self, split, prediction):
        out = super().score(split, prediction)
        frame = split.test_df
        threshold,_,_ = fit_calibration(split.train_df)
        days = frame[TIME].dt.strftime("%Y-%m-%d").to_numpy()
        rnd = np.random.default_rng(20261204)
        for panel,start,stop,count in PANELS:
            keep = (days>=start)&(days<=stop)
            f = frame.loc[keep]
            if len(f)!=count*24:
                raise ValueError("Unexpected hourly coverage")
            opening = f.capacity_factor.to_numpy()>threshold
            realised = (f.actual/f.capacity).to_numpy()>threshold
            native_error = (f.actual-f.blend-f.native).to_numpy()
            da_error = (f.actual-f.blend).to_numpy()
            masks = {"all":np.ones(len(f),bool),"open":opening,"real":realised,"both":opening&realised,
                     "missed":~opening&realised,"false_alarm":opening&~realised,"neither":~opening&~realised}
            starts = rnd.integers(count-3,size=(10000,(count+3)//4))
            ix = (starts[:,:,None]+np.arange(4)).reshape(10000,-1)[:,:count]
            for key,mask in masks.items():
                prefix = f"{panel}_{key}_"
                if not mask.any():
                    raise ValueError(f"Empty {prefix} slice")
                n = mask.reshape(count,24).sum(1)
                out.extra_metrics.update({prefix+"hours":int(mask.sum()),prefix+"days":int((n>0).sum()),
                    prefix+"native_bias_MW":float(native_error[mask].mean()),
                    prefix+"DA_bias_MW":float(da_error[mask].mean()),
                    prefix+"native_RMSE_MW":float(np.sqrt(np.mean(native_error[mask]**2))),
                    prefix+"DA_RMSE_MW":float(np.sqrt(np.mean(da_error[mask]**2))),
                    prefix+"contribution_to_MSE_gain":float(np.mean(mask*(da_error**2-native_error**2)))})
                if key in ("open","real"):
                    sums = (native_error*mask).reshape(count,24).sum(1)
                    denom = n[ix].sum(1)
                    means = sums[ix].sum(1)[denom>0]/denom[denom>0]
                    lo,hi = np.quantile(means,[.025,.975])
                    out.extra_metrics.update({prefix+"ci_low_MW":float(lo), prefix+"ci_high_MW":float(hi)})
        return out
