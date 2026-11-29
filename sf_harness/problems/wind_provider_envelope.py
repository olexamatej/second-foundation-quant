"""Hindsight lower bounds for arbitrary convex provider weights, computed only in scoring."""
import numpy as np

from sf_harness.problems.wind_revision_daily import WindDailyValue


class EnvelopeDiagnostics(WindDailyValue):
    def score(self, split, prediction):
        output = super().score(split, prediction)
        df = split.test_df

        def hourly(col):
            return df[col].to_numpy().reshape(-1, 24)

        actual = hourly("actual")
        lower = actual-hourly("hi")
        upper = actual-hourly("lo")
        if np.any(lower > upper):
            raise ValueError("Reversed provider envelope")
        da_error = actual-hourly("blend")
        best_error = np.clip(np.zeros_like(actual), lower, upper)
        best_level = np.clip(np.zeros(len(actual)), lower.mean(1), upper.mean(1))
        # For any achievable hourly residual e, Var(e) is min_c mean((e-c)^2).
        # At fixed c the optimal e is the projection of c into its feasible interval.
        left = lower.min(1, keepdims=True)
        right = upper.max(1, keepdims=True)
        for _ in range(60):
            center = (left+right)/2
            projected = np.clip(center, lower, upper)
            move_right = projected.mean(axis=1, keepdims=True) > center
            left = np.where(move_right, center, left)
            right = np.where(move_right, right, center)
        center = (left+right)/2
        shape_error = np.clip(center, lower, upper)-center
        if np.max(np.abs(shape_error.mean(axis=1))) > 1e-6:
            raise ValueError("Shape minimum failed its first-order condition")
        losses = {
            "total": (np.mean(best_error**2,axis=1),np.mean(da_error**2,axis=1)),
            "level": (best_level**2,da_error.mean(1)**2),
            "shape": (np.mean(shape_error**2,axis=1),np.var(da_error,axis=1)),
        }
        months=df.delivery_utc.iloc[::24].dt.strftime("%Y%m").to_numpy()
        groups={"all": np.ones(len(actual),dtype=bool)}
        groups.update({str(m):months==m for m in np.unique(months)})
        for name, selected in groups.items():
            for endpoint,(floor,blend) in losses.items():
                if np.any(floor > blend+1e-5):
                    raise ValueError("Envelope optimum exceeds feasible blend loss")
                metrics=output.extra_metrics
                prefix=f"{name}_{endpoint}"
                metrics[prefix+"_floor_RMS_MW"]=float(np.sqrt(floor[selected].mean()))
                metrics[prefix+"_DA_RMS_MW"]=float(np.sqrt(blend[selected].mean()))
                metrics[prefix+"_floor_fraction"]=float(floor[selected].mean()/blend[selected].mean())
            for direction,mask in (("above",lower>0),("below",upper<0)):
                subset=mask[selected]
                metrics[f"{name}_{direction}_hours"]=int(subset.sum())
                metrics[f"{name}_{direction}_days"]=int(subset.any(1).sum())
                metrics[f"{name}_{direction}_floor_SSE_fraction"]=float(
                    (best_error[selected][subset]**2).sum()/(best_error[selected]**2).sum())
        return output
