"""Dev-only attribution for the fitted blended revision coefficient in the wind ridge."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v2_core as core
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.market_index import connect
from sf_harness.problems.wind_revision_agreement import DIGEST, FEATURES, GAME, TIME, WIND, Native, day_frame


class RevisionMute(Native):
    name = "mute_blended_wind_revision"
    DEFAULTS = {"mute": False}

    def fit_predict(self, split, params):
        prediction = super().fit_predict(split, params)
        if params["mute"]:
            prediction -= split.test_df.revision_contribution.to_numpy()
        return prediction


class WindRevisionValue:
    name = "wind_revision_value"
    metric_name = "daily_shape_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        fixture = json.loads(Path(__file__).with_name("wind_revision_value_inputs.json").read_bytes())
        spool = Path(os.environ.get("SF_META_SPOOL", Path.home() / "eval-hub-spool"))
        paths = [Path(os.environ.get("SF_MARKET_DB", "/nonexistent")), spool/"market_db/live.sqlite3",
                 Path(os.environ.get("SCRATCHDIR","/tmp"))/"live_cached.sqlite3"]
        with connect(next(p for p in paths if p.is_file())) as db:
            db.execute("BEGIN")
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
            """,(GAME,min(fixture),max(fixture))).fetchall()
        keys = [list(row)[:4] for row in records]
        if len({k[0] for k in keys}) != len(keys):
            raise ValueError("Duplicate delivery day")
        first = [k for k in keys if k[0] < "2025-09-27"]
        if hashlib.sha256(json.dumps(first,separators=(",",":")).encode()).hexdigest() != DIGEST:
            raise ValueError("First window differs from the original pinned rounds")
        frames = []
        for record in records:
            key = record["delivery_day"]
            frame = day_frame(record, fixture[key])
            cutoff = min(frame.gate.iloc[0].value, int(core.training_arrays()["t"].max())+1)
            model = core.fitted(cutoff, True, 50.0)
            beta, mean, sd = model["imb"][WIND]
            col = model["I_names"].index("wind_rev")
            # The input is GW, the prediction is GW and the reported correction is MW.
            frame["revision_contribution"] = 1000*beta[col]*(frame.revision/1000-mean[col])/sd[col]
            frames.append(frame)
        test = pd.concat(frames, ignore_index=True)
        self.snapshot = {"rounds":keys, "archive":core._archive().name, "rows":
            hashlib.sha256(pd.util.hash_pandas_object(test,index=False).to_numpy().tobytes()).hexdigest()}
        return DatasetSplit(zone,test.iloc[:0].copy(),test,"actual",TIME,FEATURES+["revision_contribution"])

    def score(self, split, prediction):
        df = split.test_df
        target = (df.actual-df.blend).to_numpy()
        e = (target-prediction).reshape(-1,24)
        level = e.mean(axis=1)
        shape = e-level[:,None]
        slope = df.ramp.to_numpy().reshape(-1,24)
        steep = np.abs(slope)>=np.quantile(np.abs(slope),.75,axis=1)[:,None]
        above = (df.actual>df.hi).to_numpy().reshape(-1,24)
        below = (df.actual<df.lo).to_numpy().reshape(-1,24)
        change = prediction-df.native.to_numpy()
        metrics = {"level_RMS_MW":np.sqrt(np.mean(level**2)), "shape_RMS_MW":np.sqrt(np.mean(shape**2)),
                   "overall_RMS_MW":np.sqrt(np.mean(e**2)), "mean_error_MW":level.mean(),
                   "changed_hours":np.sum(abs(change)>1e-6), "mean_abs_change_MW":np.mean(abs(change))}
        for name,mask in dict(above=above,below=below,steep_up=steep&(slope>0),
                              steep_down=steep&(slope<0),above_steep=above&steep,below_steep=below&steep).items():
            metrics[name+"_hours"] = mask.sum()
            metrics[name+"_days"] = mask.any(axis=1).sum()
            if mask.any():
                metrics[name+"_shape_MSE"] = np.mean(shape[mask]**2)
        periods = df[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        return EvaluationOutput(self.metric_name, False, periods, np.mean(shape**2,axis=1),
               compute_data_fingerprint(self.name,"dev",periods,target,self.snapshot),
               y_true=target,y_pred=prediction,timestamps=df[TIME].astype(str).tolist(),
               extra_metrics={k:float(v) for k,v in metrics.items()})
