"""Dev-only daily-mean wind attribution, with a fixed-map core spread diagnostic."""
from datetime import date
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as core
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect
from sf_harness.problems.live_market import PRICE, SETTLEMENT, load_replay
from sf_harness.problems.wind_revision_agreement import FEATURES, GAME, TIME, WIND, Native, day_frame

DIGEST = "b18b48a6c9feea974d79be0881ac3dad140251a249c302b845dd5bfdf832d783"
START, STOP = date(2025,11,24), date(2026,2,10)


class MuteDailyMean(Native):
    name = "mute_wind_revision_daily_mean"
    DEFAULTS = {"mute_daily_mean": False}

    def fit_predict(self, split, params):
        prediction = super().fit_predict(split, params)
        if params["mute_daily_mean"]:
            prediction -= split.test_df.daily_contribution.to_numpy()
        return prediction


def add_spread(frame, record, feed, market, model):
    """The pinned native core at its own prediction boundary; prices enter only as scoring labels."""
    frame["core_spread"] = np.nan
    frame["realised_spread"] = np.nan
    if market is None:
        return
    gate = market.gate.iloc[0]
    if len(market)!=24 or str(gate.brief["delivery_day"])!=record["delivery_day"]:
        raise ValueError("Wrong spread round")
    inputs = pd.DataFrame(gate.brief["outlook"]).sort_values(TIME).reset_index(drop=True)
    inputs[TIME] = pd.to_datetime(inputs[TIME],utc=True)
    if not np.array_equal(inputs[TIME], market[TIME]) or not np.array_equal(inputs[TIME], frame[TIME]):
        raise ValueError("Mismatched spread products")
    inputs = core.with_da_view(inputs)
    for tech in core.TECHS:
        inputs[tech+"_rev"] = inputs[tech+"_da"]-feed["previous"][tech]
    inputs["returning_outage_mw"] = feed["returning"]
    recent = v1.recent_spreads(gate.spreads,inputs[TIME].dt.normalize())
    inputs = inputs.merge(recent,on=TIME,validate="one_to_one")
    frame["core_spread"] = core.predict(model,inputs)[0]
    frame["realised_spread"] = (market[SETTLEMENT]-market[PRICE]).to_numpy()


class WindDailyValue:
    name = "wind_revision_daily"
    metric_name = "daily_level_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone!="dev":
            raise ValueError("Dev only")
        feeds = json.loads(Path(__file__).with_name("wind_daily_inputs.json").read_bytes())
        spool = Path(os.environ.get("SF_META_SPOOL",Path.home()/"eval-hub-spool"))
        candidates = [Path(os.environ.get("SF_MARKET_DB","/nonexistent")),spool/"market_db/live.sqlite3",
                      Path(os.environ.get("SCRATCHDIR","/tmp"))/"live_cached.sqlite3"]
        source = next(p for p in candidates if p.is_file())
        history = Path(os.environ.get("SF_LIVE_REPLAY_HISTORY",harness_home()/"data/history"))
        _,prices,snap = load_replay(source,history,START,STOP)
        price_groups = {str(day): group for day,group in prices.groupby(prices[TIME].dt.date)}
        by_gate = {pd.Timestamp(when): (rid, version) for rid, when, version in snap["rounds"]}
        if len(by_gate) != len(snap["rounds"]):
            raise ValueError("Duplicate replay gate")
        with connect(source) as db:
            db.execute("BEGIN")
            records = db.execute("""
                SELECT b.delivery_day,b.round_id,b.history_revision,r.data_version,b.gate_utc,
                       b.first_seen_utc AS capture,r.first_seen_utc AS seen,
                       b.payload_json AS brief,r.payload_json AS release
                FROM briefs b JOIN games g USING(game_id,history_revision)
                JOIN releases r ON r.id=(SELECT MAX(v.id) FROM releases v WHERE v.game_id=b.game_id
                    AND v.history_revision=b.history_revision AND v.delivery_day=b.delivery_day)
                    AND r.source_round_id=b.round_id
                WHERE b.game_id=? AND b.delivery_day>=? AND b.delivery_day<? AND r.available AND r.complete
                    AND r.voided_by IS NULL ORDER BY b.delivery_day
            """,(GAME,str(START),str(STOP))).fetchall()
        keys = [list(r)[:4] for r in records]
        if hashlib.sha256(json.dumps(keys,separators=(",",":")).encode()).hexdigest()!=DIGEST:
            raise ValueError(f"Worker and public opening pins differ ({len(keys)} records)")
        frames=[]
        for r in records:
            day = r["delivery_day"]
            feed = feeds[day]
            f = day_frame(r,feed)
            cutoff = min(f.gate.iloc[0].value,int(core.training_arrays()["t"].max())+1)
            model = core.fitted(cutoff,True,50.0)
            col = model["I_names"].index("wind_rev")
            coef,mu,sd = model["imb"][WIND]
            f["daily_contribution"] = 1000*coef[col]*(f.revision.mean()/1000-mu[col])/sd[col]
            beta,_,scale = model["final"]
            f["price_per_mw"] = beta[-1]/scale[-1]*model["c"][WIND+1]/1000
            market = price_groups.get(day)
            if market is not None and (by_gate.get(pd.Timestamp(r["gate_utc"]))!=(r["round_id"],r["data_version"]) or snap["game"]!=GAME):
                raise ValueError("Price snapshot differs from physical snapshot")
            add_spread(f,r,feed,market,model)
            frames.append(f)
        test = pd.concat(frames,ignore_index=True)
        self.snapshot = dict(rounds=keys,archive=core._archive().name,rows=hashlib.sha256(
            pd.util.hash_pandas_object(test,index=False).to_numpy().tobytes()).hexdigest())
        return DatasetSplit("dev",test.iloc[:0].copy(),test,"actual",TIME,
                            FEATURES+["daily_contribution","price_per_mw","core_spread"])

    def score(self, split, pred):
        d=split.test_df
        target=(d.actual-d.blend).to_numpy()
        error=(target-pred).reshape(-1,24)
        level=error.mean(1)
        change=(pred-d.native.to_numpy()).reshape(-1,24)
        delta_price=(pred-d.native.to_numpy())*d.price_per_mw.to_numpy()
        spread_error=(d.realised_spread-d.core_spread-delta_price).to_numpy().reshape(-1,24)
        valid=np.isfinite(spread_error).all(1)
        contribution=d.daily_contribution.to_numpy()[::24]
        metrics=dict(level_RMS_MW=np.sqrt(np.mean(level**2)),shape_RMS_MW=np.sqrt(np.mean((error-level[:,None])**2)),
                     overall_RMS_MW=np.sqrt(np.mean(error**2)),max_within_day_change_MW=np.ptp(change,axis=1).max(),
                     mean_abs_change_MW=abs(change).mean(),price_per_MW_mean=d.price_per_mw.mean(),
                     mean_abs_price_change=abs(delta_price).mean(),spread_days=valid.sum(),
                     brief_seen_before_release_days=(d.capture.iloc[::24]<d.seen.iloc[::24]).sum())
        if valid.any():
            metrics["core_spread_level_RMS"]=np.sqrt(np.mean(spread_error[valid].mean(1)**2))
            metrics["core_spread_hourly_RMS"]=np.sqrt(np.mean(spread_error[valid]**2))
        for name,mask in (("positive",contribution>0),("negative",contribution<0)):
            metrics[name+"_days"]=mask.sum()
            if mask.any():
                metrics[name+"_level_MSE"]=np.mean(level[mask]**2)
        periods=d[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        return EvaluationOutput(self.metric_name,False,periods,level**2,
            compute_data_fingerprint(self.name,"dev",periods,target,self.snapshot),y_true=target,
            y_pred=pred,timestamps=d[TIME].astype(str).tolist(),extra_metrics={k:float(v) for k,v in metrics.items()})
