"""Gate-known nonlinear upper-tail probabilities and wind corrections on two matched dev panels."""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.tree import DecisionTreeClassifier

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.wind_early_max import WindEarlyMax
from sf_harness.problems.wind_revision_agreement import FEATURES, TIME, Native
from sf_harness.problems.wind_revision_daily import WindDailyValue


def features(frame):
    return np.column_stack((frame.blend, frame.hi-frame.blend, frame.blend-frame.lo,
                            frame.revision, frame.agreement, frame.ramp))


def forest_estimates(train, test):
    x, query = features(train), features(test)
    residual = (train.actual-train.blend-train.native).to_numpy()
    above = (train.actual>train.hi).to_numpy()
    global_means = np.array([above.mean(), residual.mean()])
    if len(train)%24 or not np.all(train.groupby(train[TIME].dt.date).size()==24):
        raise ValueError("Incomplete training days")
    hours = np.arange(len(train)).reshape(-1,24)
    rng = np.random.default_rng(20261202)
    estimates = np.zeros((len(query),2))
    for tree_id in range(64):
        ids = hours[rng.integers(len(hours),size=len(hours))].ravel()
        tree = DecisionTreeClassifier(max_depth=3,min_samples_leaf=96,random_state=tree_id)
        tree.fit(x[ids],above[ids])
        leaf = tree.apply(x[ids])
        size = tree.tree_.node_count
        count = np.bincount(leaf,minlength=size)
        sums = np.column_stack([np.bincount(leaf,weights=y[ids],minlength=size) for y in (above,residual)])
        leaf_means = (sums+48*global_means)/(count[:,None]+48)
        estimates += leaf_means[tree.apply(query)]
    return estimates/64


class ConstantBias(Native):
    name = "training_wind_bias"

    def fit_predict(self, split, params):
        t = split.train_df
        return super().fit_predict(split,params)+(t.actual-t.blend-t.native).mean()


class NonlinearTail(Native):
    name = "nonlinear_wind_tail"
    DEFAULTS = {"tail_model":False}

    def fit_predict(self, split, params):
        prediction = super().fit_predict(split,params)
        if params["tail_model"]:
            prediction += forest_estimates(split.train_df,split.test_df)[:,1]
        return prediction


class WindNonlinearTail:
    name = "wind_nonlinear_tail"
    metric_name = "daily_hourly_wind_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone!="dev":
            raise ValueError("Dev only")
        early, winter = WindEarlyMax(), WindDailyValue()
        first = early.load_split(zone)
        second = winter.load_split(zone)
        cols = [TIME,*FEATURES,"actual","seen"]
        test = pd.concat([first.test_df[cols],second.test_df[cols]],ignore_index=True)
        train = first.train_df.loc[first.train_df.seen<=test.capture.min(),cols].copy()
        if len(train)<30*24 or test[TIME].duplicated().any() or len(test)!=130*24:
            raise ValueError("Cohort or release clock mismatch")
        self.pin = {"early":early.pin,"winter":winter.snapshot,"train_days":train[TIME].iloc[::24].astype(str).tolist()}
        return DatasetSplit(zone,train,test,"actual",TIME,FEATURES)

    def score(self, split, prediction):
        t, d = split.train_df, split.test_df
        prob, adjustment = forest_estimates(t,d).T
        p0 = float((t.actual>t.hi).mean())
        above, below = (d.actual>d.hi).to_numpy(), (d.actual<d.lo).to_numpy()
        target = (d.actual-d.blend).to_numpy()
        native_error = target-d.native.to_numpy()
        err = (target-prediction).reshape(-1,24)
        level = err.mean(1)
        metrics = dict(total_RMS_MW=np.sqrt(np.mean(err**2)),level_RMS_MW=np.sqrt(np.mean(level**2)),
                       shape_RMS_MW=np.sqrt(np.mean((err-level[:,None])**2)),train_days=len(t)//24,
                       training_prevalence=p0,training_bias_MW=(t.actual-t.blend-t.native).mean(),
                       upward_changed_hours=np.sum(prediction>d.native.to_numpy()+1e-6),
                       predicted_above_hours=np.sum((prediction+d.blend.to_numpy())>d.hi.to_numpy()),
                       perfect_upside_gain_ceiling_MW2=np.mean(above*np.maximum(native_error,0)**2))
        loss = err.ravel()**2
        for name,mask in (("above",above),("below",below),("inside",~(above|below)),
                          ("upward_false_alarm",(adjustment>0)&~above)):
            metrics[name+"_hours"] = mask.sum()
            metrics[name+"_days"] = mask.reshape(-1,24).any(1).sum()
            if mask.any():
                metrics[name+"_MSE"] = loss[mask].mean()
        summer = (d[TIME]<pd.Timestamp("2025-09-01",tz="UTC")).to_numpy()
        for name,mask in (("summer",summer),("winter",~summer)):
            y, p = above[mask], prob[mask]
            metrics[name+"_AUC"] = roc_auc_score(y,p)
            metrics[name+"_Brier"] = np.mean((y-p)**2)
            metrics[name+"_climatology_Brier"] = np.mean((y-p0)**2)
            metrics[name+"_above_rate"] = y.mean()
            high = p>=np.quantile(p,.80)
            metrics[name+"_highest_quintile_rate"] = y[high].mean()
            metrics[name+"_highest_quintile_hours"] = high.sum()
        days = d[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        return EvaluationOutput(self.metric_name,False,days,(err**2).mean(1),
                compute_data_fingerprint(self.name,"dev",days,target,self.pin),y_true=target,y_pred=prediction,
                timestamps=d[TIME].astype(str).tolist(),extra_metrics={k:float(v) for k,v in metrics.items()},
                hourly_results={"above":above.astype(float).tolist(),"probability":prob.tolist()})
