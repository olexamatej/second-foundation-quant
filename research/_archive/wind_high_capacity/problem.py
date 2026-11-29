"""Dev-only physical attribution of a high wind capacity-factor correction."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.market_index import connect
from sf_harness.problems.wind_revision_agreement import FEATURES, GAME, TIME, Native, day_frame


def fit_calibration(train):
    residual = (train.actual - train.blend - train.native).to_numpy()
    threshold = float(train.capacity_factor.quantile(0.8))
    excess = np.maximum(train.capacity_factor.to_numpy() - threshold, 0)
    bias = float(residual.mean())
    if excess @ excess == 0:
        raise ValueError("No high capacity-factor training hours")
    return threshold, bias, float(excess @ (residual-bias) / (excess @ excess))


class Bias(Native):
    name = "constant_wind_bias"

    def fit_predict(self, split, params):
        _, bias, _ = fit_calibration(split.train_df)
        return super().fit_predict(split, params) + bias


class HighCapacity(Bias):
    name = "high_capacity_wind"
    DEFAULTS = {"high_capacity":False}

    def fit_predict(self, split, params):
        prediction = super().fit_predict(split, params)
        if params["high_capacity"]:
            threshold, _, slope = fit_calibration(split.train_df)
            prediction += slope * np.maximum(split.test_df.capacity_factor.to_numpy()-threshold, 0)
        return prediction


def read_group(db, keys):
    rows = db.execute("""
        SELECT b.delivery_day,b.round_id,b.history_revision,r.data_version,b.gate_utc,
               b.first_seen_utc AS capture,r.first_seen_utc AS seen,
               b.payload_json AS brief,r.payload_json AS release
        FROM briefs b JOIN games g USING(game_id,history_revision)
        JOIN releases r ON r.id=(SELECT MAX(v.id) FROM releases v WHERE v.game_id=b.game_id
            AND v.history_revision=b.history_revision AND v.delivery_day=b.delivery_day)
            AND r.source_round_id=b.round_id
        WHERE b.game_id=? AND b.delivery_day BETWEEN ? AND ? AND r.available AND r.complete
            AND r.voided_by IS NULL ORDER BY b.delivery_day
    """,(GAME,keys[0][0],keys[-1][0])).fetchall()
    if [list(row)[:4] for row in rows] != keys:
        raise ValueError("Public round or release does not match the worker")
    return rows


class WindHighCapacity:
    name = "wind_high_capacity"
    metric_name = "daily_hourly_wind_MSE_MW2"
    higher_is_better = False

    def test_rows(self, db, keys):
        return read_group(db, keys)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        raw = Path(__file__).with_name("wind_high_capacity_inputs.json").read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        fixture = json.loads(raw)
        spool = Path(os.environ.get("SF_META_SPOOL",Path.home()/"eval-hub-spool"))
        candidates = [Path(os.environ.get("SF_MARKET_DB","/nonexistent")), spool/"market_db/live.sqlite3",
                      Path(os.environ.get("SCRATCHDIR","/tmp"))/"live_cached.sqlite3"]
        with connect(next(p for p in candidates if p.is_file())) as db:
            db.execute("BEGIN")
            training = read_group(db,fixture["train"])
            test = self.test_rows(db,fixture["test"])
        first_capture = min(pd.Timestamp(r["capture"]) for r in test)
        first_gate = min(pd.Timestamp(r["gate_utc"]) for r in test)
        train = [r for r in training if pd.Timestamp(r["seen"])<=first_capture and
                 pd.Timestamp(r["delivery_day"],tz="UTC")+pd.Timedelta(days=1)<=first_gate]
        groups = []
        for rows in (train,test):
            days = []
            for r in rows:
                frame = day_frame(r,fixture["feeds"][r["delivery_day"]])
                outlook = pd.DataFrame(json.loads(r["brief"])["outlook"]).sort_values(TIME)
                capacity = outlook.wind_installed_mw.to_numpy(float)
                if not np.isfinite(capacity).all() or np.any(capacity<=0):
                    raise ValueError("Unknown opening wind capacity")
                frame["capacity"] = capacity
                frame["capacity_factor"] = frame.blend.to_numpy()/capacity
                days.append(frame)
            groups.append(pd.concat(days,ignore_index=True))
        self.row_digest = hashlib.sha256(pd.util.hash_pandas_object(pd.concat(groups),index=False).to_numpy().tobytes()).hexdigest()
        return DatasetSplit(zone,*groups,"actual",TIME,FEATURES+["capacity","capacity_factor"])

    def score(self, split, prediction):
        train,d = split.train_df,split.test_df
        target = (d.actual-d.blend).to_numpy()
        threshold,bias,slope = fit_calibration(train)
        error = target-prediction
        native = target-d.native.to_numpy()
        control = native-bias
        exposed = (d.capacity_factor>threshold).to_numpy()
        above,below = (d.actual>d.hi).to_numpy(),(d.actual<d.lo).to_numpy()
        excess = np.maximum(d.capacity_factor.to_numpy()-threshold,0)
        high = excess>0
        daily = (error**2).reshape(-1,24).mean(1)
        level = error.reshape(-1,24).mean(1)
        gain = (control**2-error**2).reshape(-1,24).mean(1)
        rng = np.random.default_rng(20261203)
        starts = rng.integers(len(gain)-3,size=(10000,(len(gain)+3)//4))
        ix = (starts[:,:,None]+np.arange(4)).reshape(10000,-1)[:,:len(gain)]
        lo,hi = np.quantile(gain[ix].mean(1),[.025,.975])
        metrics = dict(train_days=len(train)//24,test_days=len(d)//24,threshold=threshold,bias_MW=bias,
            slope_MW_per_unit_CF=slope,rmse_MW=np.mean(daily)**.5,level_RMS_MW=np.mean(level**2)**.5,
            shape_RMS_MW=np.mean((error.reshape(-1,24)-level[:,None])**2)**.5,
            gain_ci_low=lo,gain_ci_high=hi,ex5_gain=np.sort(gain)[:-5].mean(),
            outside_capacity_hours=np.sum((d.actual>d.capacity)|(d.actual<0)),
            actual_fraction_max=(d.actual/d.capacity).max(),actual_fraction_mean=(d.actual/d.capacity).mean(),
            exposed_perfect_uplift_ceiling_MW2=np.mean(exposed*np.maximum(control,0)**2),
            nonhigh_max_shift_vs_bias_MW=np.abs(control[~high]-error[~high]).max())
        masks = {"high":exposed,"other":~exposed,"above":above,"below":below,"inside":~(above|below),
                 "high_above":high&above,"high_below":high&below,"high_inside":high&~(above|below),
                 "high_rising":high&(d.ramp.to_numpy()>0),"high_falling":high&(d.ramp.to_numpy()<0)}
        for month in sorted(d[TIME].dt.strftime("%Y-%m").unique()):
            masks[month] = (d[TIME].dt.strftime("%Y-%m")==month).to_numpy()
        for key,mask in masks.items():
            metrics[key+"_hours"] = mask.sum()
            metrics[key+"_days"] = mask.reshape(-1,24).any(1).sum()
            if mask.any():
                metrics[key+"_signed_error_MW"] = error[mask].mean()
                metrics[key+"_MSE"] = (error[mask]**2).mean()
        days = d[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        fingerprint = compute_data_fingerprint(self.name,"dev",days,target,{"fixture":self.digest,"rows":self.row_digest})
        return EvaluationOutput(self.metric_name,False,days,daily,fingerprint,y_true=target,y_pred=prediction,
            timestamps=d[TIME].astype(str).tolist(),extra_metrics={k:float(v) for k,v in metrics.items()})
