"""Matched dev test of a previous wind run exceeding the latest provider maximum."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.market_index import connect
from sf_harness.problems.wind_revision_agreement import FEATURES, GAME, TIME, Native, day_frame

COHORT = "b7fad9026aac808eba29813350bce42c597403015a084d28a45db472a51698aa"


def fitted_slope(train):
    x = train.older_excess.to_numpy()
    residual = (train.actual - train.blend - train.native).to_numpy()
    denominator = x @ x
    if denominator <= 0:
        raise ValueError("No positive training exposure")
    return float(x @ residual / denominator)


class EarlierMaximum(Native):
    name = "wind_previous_maximum"
    DEFAULTS = {"use_earlier_maximum": False}

    def fit_predict(self, split, params):
        forecast = super().fit_predict(split, params)
        if params["use_earlier_maximum"]:
            forecast += fitted_slope(split.train_df) * split.test_df.older_excess.to_numpy()
        return forecast


def conditional_slope(frame):
    """Partial slope after removing day intercepts and three fixed gate covariates."""
    values = pd.DataFrame({
        "x": frame.older_excess, "residual": frame.actual-frame.blend-frame.native,
        "revision": frame.revision, "blend": frame.blend, "range": frame.hi-frame.lo,
    })
    centered = values-values.groupby(frame[TIME].dt.normalize()).transform("mean")
    nuisance = centered[["revision","blend","range"]].to_numpy()
    pair = centered[["x","residual"]].to_numpy()
    x, y = (pair-nuisance @ np.linalg.lstsq(nuisance,pair,rcond=None)[0]).T
    if x @ x <= 1e-9:
        raise ValueError("No independent gap variation")
    return float(x @ y / (x @ x))


class WindEarlyMax:
    name = "wind_early_max"
    metric_name = "daily_hourly_wind_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        fixture = json.loads(Path(__file__).with_name("wind_early_max_inputs.json").read_bytes())
        manifest = fixture["cohort"]
        encoded = json.dumps(manifest,separators=(",",":")).encode()
        if hashlib.sha256(encoded).hexdigest()!=COHORT:
            raise ValueError("Incorrect public cohort")
        spool = Path(os.environ.get("SF_META_SPOOL",Path.home()/"eval-hub-spool"))
        candidates = [Path(os.environ.get("SF_MARKET_DB","/nonexistent")),spool/"market_db/live.sqlite3",
                      Path(os.environ.get("SCRATCHDIR","/tmp"))/"live_cached.sqlite3"]
        with connect(next(p for p in candidates if p.is_file())) as db:
            db.execute("BEGIN")
            groups = {}
            for name, keys in manifest.items():
                records = db.execute("""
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
                if [list(row)[:4] for row in records] != keys:
                    raise ValueError(f"Round or release mismatch in {name}")
                groups[name] = records
        first_gate = min(pd.Timestamp(r["gate_utc"]) for r in groups["test"])
        first_capture = min(pd.Timestamp(r["capture"]) for r in groups["test"])
        groups["train"] = [r for r in groups["train"] if pd.Timestamp(r["seen"]) <= first_capture and
                           pd.Timestamp(r["delivery_day"],tz="UTC")+pd.Timedelta(days=1) <= first_gate]
        if len(groups["train"]) < 30:
            raise ValueError(f'Only {len(groups["train"])} already-released training days')
        parts = {}
        for name, records in groups.items():
            frames = []
            for row in records:
                feed = fixture["days"][row["delivery_day"]]
                f = day_frame(row,feed)
                f["older_excess"] = np.maximum(np.asarray(feed["previous_max"])-f.hi,0)
                frames.append(f)
            parts[name] = pd.concat(frames,ignore_index=True)
        digest = hashlib.sha256()
        for name in ("train","test"):
            digest.update(pd.util.hash_pandas_object(parts[name],index=False).to_numpy().tobytes())
        self.pin = {"rows":digest.hexdigest(),"cohort":COHORT}
        return DatasetSplit(zone,parts["train"],parts["test"],"actual",TIME,FEATURES+["older_excess"])

    def score(self, split, prediction):
        df = split.test_df
        target = (df.actual-df.blend).to_numpy()
        err = (target-prediction).reshape(-1,24)
        native_err = target-df.native.to_numpy()
        level = err.mean(1)
        sq = err.ravel()**2
        x = df.older_excess.to_numpy()
        active = x>0
        above = (df.actual>df.hi).to_numpy()
        below = (df.actual<df.lo).to_numpy()
        ramp = abs(df.ramp.to_numpy().reshape(-1,24))
        steep = (ramp>=np.quantile(ramp,.75,axis=1)[:,None]).ravel()
        delta = prediction-df.native.to_numpy()
        metrics = dict(train_days=len(split.train_df)//24, train_beta=fitted_slope(split.train_df),
                       train_exposed_hours=int((split.train_df.older_excess>0).sum()),
                       test_partial_beta=conditional_slope(df),total_RMS_MW=np.sqrt(sq.mean()),
                       level_RMS_MW=np.sqrt(np.mean(level**2)),shape_RMS_MW=np.sqrt(np.mean((err-level[:,None])**2)),
                       max_inactive_shift_MW=abs(delta[~active]).max() if (~active).any() else 0.,
                       positive_gap_median_MW=np.median(x[active]),mean_abs_shift_MW=abs(delta).mean(),
                       hindsight_positive_gain_ceiling_MW2=np.mean(active*np.maximum(native_err,0)**2))
        masks = dict(active=active,inactive=~active,above=above,below=below,inside=~(above|below),
                     active_above=active&above,active_below=active&below,active_inside=active&~(above|below),
                     active_steep=active&steep,active_above_steep=active&above&steep)
        for name, mask in masks.items():
            metrics[name+"_hours"] = mask.sum()
            metrics[name+"_days"] = mask.reshape(-1,24).any(1).sum()
            if mask.any():
                metrics[name+"_MSE"] = sq[mask].mean()
        days=df[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        return EvaluationOutput(self.metric_name,False,days,np.mean(err**2,axis=1),
            compute_data_fingerprint(self.name,"dev",days,target,self.pin),y_true=target,y_pred=prediction,
            timestamps=df[TIME].astype(str).tolist(),extra_metrics={k:float(v) for k,v in metrics.items()})
