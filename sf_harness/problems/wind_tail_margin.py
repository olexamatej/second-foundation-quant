"""Probability-only attribution for the native forecast's distance below the upper provider."""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from sf_harness.problems.wind_nonlinear_tail import WindNonlinearTail


class MarginDiagnostics(WindNonlinearTail):
    def score(self, split, prediction):
        output = super().score(split,prediction)
        train, test = split.train_df, split.test_df
        errors = np.sort((train.actual-train.blend-train.native).to_numpy())
        threshold = (test.hi-test.blend-test.native).to_numpy()
        probability = 1-np.searchsorted(errors,threshold,side="right")/len(errors)
        event = (test.actual>test.hi).to_numpy()
        summer = (test.delivery_utc<pd.Timestamp("2025-09-01",tz="UTC")).to_numpy()
        for name,mask in (("summer",summer),("winter",~summer)):
            p, y = probability[mask], event[mask]
            high = p>=np.quantile(p,.80)
            output.extra_metrics[name+"_margin_AUC"] = float(roc_auc_score(y,p))
            output.extra_metrics[name+"_margin_Brier"] = float(np.mean((y-p)**2))
            output.extra_metrics[name+"_margin_top_rate"] = float(y[high].mean())
        output.hourly_results["margin_probability"] = probability.tolist()
        return output
