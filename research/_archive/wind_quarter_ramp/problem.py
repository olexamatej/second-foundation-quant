"""A single train-residualized within-hour wind ramp on gate-low delivery hours."""
import hashlib
import json
from pathlib import Path

import numpy as np

from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.wind_capacity_conditioning import PANELS, WindConditioning
from sf_harness.problems.wind_revision_agreement import Native, TIME


def controls(frame):
    return np.column_stack((np.ones(len(frame)), frame.blend, frame.ramp))


def calibration(train):
    threshold = train.capacity_factor.quantile(.8)
    low = train[train.capacity_factor<=threshold]
    design = controls(low)
    nuisance, _, rank, _ = np.linalg.lstsq(design,low.quarter,rcond=None)
    if rank != design.shape[1]:
        raise ValueError("Hourly controls are collinear")
    innovation = low.quarter.to_numpy()-design@nuisance
    power = innovation@innovation
    if power/len(low)<1e-8:
        raise ValueError("No quarter-hour variation after hourly controls")
    residual = (low.actual-low.blend-low.native).to_numpy()
    return threshold, nuisance, float(innovation@residual/power), np.sqrt(power/len(low))


class QuarterRamp(Native):
    name = "quarter_ramp_wind"
    DEFAULTS = {"quarter_ramp":False}

    def fit_predict(self, split, params):
        native = super().fit_predict(split,params)
        if params["quarter_ramp"]:
            threshold, nuisance, slope, _ = calibration(split.train_df)
            frame = split.test_df
            signal = frame.quarter.to_numpy()-controls(frame)@nuisance
            native += np.where(frame.capacity_factor<=threshold,slope*signal,0)
        return native


class WindQuarter(WindConditioning):
    name = "wind_quarter_ramp"
    metric_name = "gate_low_wind_SSE_per_24h_MW2"

    def load_split(self, zone):
        split = super().load_split(zone)
        raw = Path(__file__).with_name("wind_quarter_inputs.json").read_bytes()
        self.quarter_digest = hashlib.sha256(raw).hexdigest()
        curves = json.loads(raw)
        for frame in (split.train_df,split.test_df):
            days = frame[TIME].iloc[::24].dt.strftime("%Y-%m-%d")
            values = np.asarray([curves[d] for d in days],dtype=float)
            if values.shape!=(len(days),24) or not np.isfinite(values).all():
                raise ValueError("Incomplete quarter-hour input")
            frame["quarter"] = values.ravel()
        split.feature_cols = [*split.feature_cols,"quarter"]
        return split

    def score(self, split, prediction):
        f = split.test_df
        target = (f.actual-f.blend).to_numpy()
        native_error = target-f.native.to_numpy()
        error = target-prediction
        threshold,nuisance,slope,train_rms = calibration(split.train_df)
        eligible = (f.capacity_factor<=threshold).to_numpy()
        surprise = (f.actual/f.capacity>threshold).to_numpy() & eligible
        signal = f.quarter.to_numpy()-controls(f)@nuisance
        change = prediction-f.native.to_numpy()
        days = f[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        day_array = np.asarray(days)
        gain = np.where(eligible,native_error**2-error**2,0.).reshape(-1,24).mean(1)
        daily = np.where(eligible,error**2,0.).reshape(-1,24).mean(1)
        level = error.reshape(-1,24).mean(1)
        metrics = dict(train_days=len(split.train_df)//24,threshold=threshold,train_slope=slope,
            train_residual_ramp_RMS_MW=train_rms,test_residual_ramp_RMS_MW=np.sqrt(np.mean(signal[eligible]**2)),
            test_raw_ramp_RMS_MW=np.sqrt(np.mean(f.quarter.to_numpy()[eligible]**2)),
            all_RMSE_MW=np.sqrt(np.mean(error**2)),level_RMS_MW=np.sqrt(np.mean(level**2)),
            shape_RMS_MW=np.sqrt(np.mean((error.reshape(-1,24)-level[:,None])**2)),
            high_max_abs_change_MW=np.max(np.abs(change[~eligible])),
            perfect_positive_surprise_ceiling_MW2=np.mean(surprise*np.maximum(native_error,0)**2),
            ex5_gain_MW2=np.sort(gain)[:-5].mean(),mean_abs_eligible_change_MW=np.abs(change[eligible]).mean())
        rng = np.random.default_rng(20261205)
        samples = np.zeros(10000)
        masks = dict(low=eligible,surprise=surprise,correct_low=eligible&~surprise,
            positive_signal=eligible&(signal>0),negative_signal=eligible&(signal<0),
            rising_hour=eligible&(f.ramp.to_numpy()>0),falling_hour=eligible&(f.ramp.to_numpy()<0))
        for panel, start, stop, count in PANELS:
            panel_days = (day_array>=start)&(day_array<=stop)
            panel_hours = np.repeat(panel_days,24)
            masks[panel] = panel_hours&eligible
            masks[panel+"_surprise"] = panel_hours&surprise
            g = gain[panel_days]
            if len(g)!=count:
                raise ValueError("Unexpected dev panel")
            starts = rng.integers(count-3,size=(len(samples),(count+3)//4))
            indices = (starts[:,:,None]+np.arange(4)).reshape(len(samples),-1)[:,:count]
            samples += g[indices].sum(1)
        metrics["gain_ci_low"],metrics["gain_ci_high"] = np.quantile(samples/len(days),[.025,.975])
        for name,mask in masks.items():
            metrics[name+"_hours"] = mask.sum()
            metrics[name+"_days"] = mask.reshape(-1,24).any(1).sum()
            if mask.any():
                metrics[name+"_RMSE_MW"] = np.sqrt(np.mean(error[mask]**2))
                metrics[name+"_bias_MW"] = np.mean(error[mask])
                metrics[name+"_gain_MW2"] = np.mean(native_error[mask]**2-error[mask]**2)
        fingerprint = compute_data_fingerprint(self.name,"dev",days,target,dict(
            cohort=self.digest, rows=self.row_digest,quarter=self.quarter_digest))
        return EvaluationOutput(self.metric_name,False,days,daily,fingerprint,y_true=target,y_pred=prediction,
            timestamps=f[TIME].astype(str).tolist(),extra_metrics={k:float(v) for k,v in metrics.items()},
            hourly_results={"gate_low":eligible.astype(int).tolist(),"surprise":surprise.astype(int).tolist()})
