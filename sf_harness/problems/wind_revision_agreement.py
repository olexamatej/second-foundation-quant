"""Dev-only reconstructed wind MW comparison. No order or price outcomes."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2
from bot.features import PROVIDERS
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.market_index import connect

START, STOP = "2025-08-29", "2025-09-27"
DIGEST = "c16550e11245b2f19c3c87aa2f79a899d30191d6ea159bc74e58177c2b3541c5"
GAME = "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de"
TIME = "delivery_utc"
FEATURES = ["native", "blend", "revision", "agreement", "lo", "hi", "ramp", "gate", "capture"]
WIND = list(v2.TARGETS).index("wind")


def day_frame(record, feed):
    brief = json.loads(record["brief"])
    day = pd.DataFrame(brief["outlook"]).sort_values(TIME).reset_index(drop=True)
    day[TIME] = pd.to_datetime(day[TIME], utc=True)
    hours = pd.date_range(record["delivery_day"], periods=24, freq="h", tz="UTC")
    gate = pd.Timestamp(record["gate_utc"])
    if not hours.equals(pd.DatetimeIndex(day[TIME])) or gate != hours[0]-pd.Timedelta(hours=12):
        raise ValueError("Invalid opening or products")
    if any(not np.allclose(day[c], late, atol=0.1, rtol=0) for c,late in feed["late"].items()):
        raise ValueError(f'Latest runs differ from opening on {record["delivery_day"]}')
    day = v2.with_da_view(day)
    for tech in v2.TECHS:
        day[tech+"_rev"] = day[tech+"_da"] - feed["previous"][tech]
    day["returning_outage_mw"] = feed["returning"]
    cutoff = min(gate.value, int(v2.training_arrays()["t"].max())+1)
    model = v2.fitted(cutoff, True, 50.0)
    matrix = v2.imbalance_features(day, True)[model["I_names"]].to_numpy()
    native = 1000*v1.ridge_predict(model["imb"][WIND], matrix)
    labels = {pd.Timestamp(r["delivery_start"]):r["wind_mw"]
              for r in json.loads(record["release"])["realised_fundamentals"] if r.get("realised_available")}
    providers = day[["wind_"+p for p in PROVIDERS]].to_numpy()
    frame = pd.DataFrame({TIME:hours, "native":native, "blend":day.wind_da, "revision":day.wind_rev,
                         "agreement":feed["agreement"], "lo":providers.min(1), "hi":providers.max(1),
                         "ramp":np.gradient(day.wind_da), "gate":gate, "capture":pd.Timestamp(record["capture"]),
                         "seen":pd.Timestamp(record["seen"]), "actual":[labels[h] for h in hours]})
    if not np.isfinite(frame.select_dtypes("number").to_numpy()).all():
        raise ValueError("Nonfinite joined input or label")
    return frame


class WindAgreement:
    name = "wind_revision_agreement"
    metric_name = "daily_shape_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        data = json.loads(Path(__file__).with_name("wind_revision_inputs.json").read_bytes())
        spool = Path(os.environ.get("SF_META_SPOOL", Path.home()/"eval-hub-spool"))
        db_path = next(p for p in [Path(os.environ.get("SF_MARKET_DB","/nonexistent")),
                         spool/"market_db/live.sqlite3",Path(os.environ.get("SCRATCHDIR","/tmp"))/"live_cached.sqlite3"]
                       if p.is_file())
        with connect(db_path) as db:
            db.execute("BEGIN")
            rows = db.execute("""
                SELECT b.delivery_day, b.round_id, b.history_revision, r.data_version, b.gate_utc,
                       b.first_seen_utc AS capture, r.first_seen_utc AS seen,
                       b.payload_json AS brief, r.payload_json AS release
                FROM briefs b JOIN games g USING(game_id,history_revision)
                JOIN releases r ON r.id=(SELECT max(v.id) FROM releases v WHERE v.game_id=b.game_id
                  AND v.history_revision=b.history_revision AND v.delivery_day=b.delivery_day)
                  AND r.source_round_id=b.round_id
                WHERE b.game_id=? AND b.delivery_day>=? AND b.delivery_day<? AND r.available
                  AND r.complete AND r.voided_by IS NULL ORDER BY b.delivery_day
            """,(GAME,min(data),STOP)).fetchall()
        panel = [list(r)[:4] for r in rows if r["delivery_day"] >= START]
        if hashlib.sha256(json.dumps(panel,separators=(",",":")).encode()).hexdigest()!=DIGEST:
            raise ValueError("Scored round pin mismatch")
        groups = [[],[]]
        for r in rows:
            groups[int(r["delivery_day"] >= START)].append(day_frame(r,data[r["delivery_day"]]))
        train, test = [pd.concat(group,ignore_index=True) for group in groups]
        self.fingerprint = hashlib.sha256(pd.util.hash_pandas_object(pd.concat([train,test]),
                                            index=False).to_numpy().tobytes()).hexdigest()
        return DatasetSplit(zone,train,test,"actual",TIME,FEATURES)

    def score(self, split, y_pred):
        d = split.test_df
        actual = d.actual.to_numpy()
        error = (actual-d.blend.to_numpy()-y_pred).reshape(-1,24)
        daily = error.mean(1)
        sq = (error-daily[:,None]).ravel()**2
        change = y_pred-d.native.to_numpy()
        metrics = dict(bias_MW=daily.mean(),level_RMS_MW=np.mean(daily**2)**.5,
                       shape_RMS_MW=sq.mean()**.5,changed_hours=(abs(change)>1e-6).sum(),
                       max_abs_daily_shift_MW=abs(change.reshape(-1,24).mean(1)).max())
        ramp = abs(d.ramp.to_numpy()).reshape(-1,24)
        steep = (ramp>=np.quantile(ramp,.75,axis=1)[:,None]).ravel()
        above = actual>d.hi
        masks = dict(up=d.agreement==1,down=d.agreement==-1,mixed=d.agreement==0,above=above,
                     below=actual<d.lo,above_nonsteep=above & ~steep,steep=steep)
        for prefix, sign in [('pos',1),('neg',-1)]:
            for lower, upper in [(0,250),(250,750),(750,np.inf)]:
                b = (sign*d.revision>lower) & (sign*d.revision<=upper)
                for k,m in [('unanimous',d.agreement==sign),('mixed',d.agreement==0)]:
                    masks[f'{prefix}_{lower}_{k}']=b&m
        for k,mask in masks.items():
            metrics[k+'_hours']=np.sum(mask)
            metrics[k+'_days']=np.asarray(mask).reshape(-1,24).any(1).sum()
            if np.any(mask):
                metrics[k+'_MSE']=sq[mask].mean()
        periods=d[TIME].iloc[::24].dt.strftime('%Y-%m-%d').tolist()
        return EvaluationOutput(self.metric_name,False,periods,sq.reshape(-1,24).mean(1),
               compute_data_fingerprint(self.name,"dev",periods,actual,self.fingerprint),
               y_true=actual-d.blend.to_numpy(),y_pred=y_pred,timestamps=d[TIME].astype(str).tolist(),
               extra_metrics={k:float(v) for k,v in metrics.items()})


class Native:
    name = "full_feed_native_wind"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return split.test_df.native.to_numpy(float).copy()


class Agreement(Native):
    name = "wind_provider_revision_agreement"
    DEFAULTS = {"agreement":False}

    def fit_predict(self, split, params):
        if not params["agreement"]:
            return super().fit_predict(split,params)
        history, blocks = [], []
        for scored, frame in [(False,split.train_df),(True,split.test_df)]:
            for _,day in frame.groupby(frame[TIME].dt.normalize(),sort=True):
                x=day.agreement.to_numpy(float)
                x=x-x.mean()
                if scored:
                    eligible=[(xy,xx) for end,seen,xy,xx in history if end<=day.gate.iloc[0]
                              and seen<=day.capture.iloc[0]][-30:]
                    beta=0.0
                    if len(eligible)==30:
                        xy,xx=np.sum(eligible,axis=0)
                        if xx>0:
                            beta=xy/xx
                    blocks.append(day.native.to_numpy()+beta*x)
                residual=(day.actual-day.blend-day.native).to_numpy()
                history.append((day[TIME].iloc[-1]+pd.Timedelta(hours=1),day.seen.iloc[0],
                                x@(residual-residual.mean()), x@x))
        return np.concatenate(blocks)
