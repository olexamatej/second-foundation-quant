"""Shared: causal trailing biases of DA − D̂ (global as v2rd.bias, per hour, per block) and paired-Δ statistics."""
import numpy as np, pandas as pd
BLK = [(0, 5), (6, 9), (10, 15), (16, 19), (20, 23)]
def blk(h): return next(i for i, (a, b) in enumerate(BLK) if a <= h <= b)

def biases(r: pd.Series, days, gate_hour=12):
    """r: Series DA − D̂ indexed by delivery t (UTC, NaN dropped). For each delivery day D (gate = D−1 12:00 UTC),
    return dict day -> dict(g7, h7[24], h14[24], b14[5], n7) using hours t with gate − W ≤ t and t + 1 h ≤ gate."""
    r = r.dropna().sort_index()
    t = r.index; v = r.to_numpy(); hr = t.hour.to_numpy(); bk = np.array([blk(h) for h in hr])
    out = {}
    for d in days:
        g = pd.Timestamp(d, tz="UTC") - pd.Timedelta(days=1) + pd.Timedelta(hours=gate_hour)
        res = {}
        for W in (7, 14):
            m = (t >= g - pd.Timedelta(days=W)) & (t + pd.Timedelta(hours=1) <= g)
            vv, hh, bb = v[m], hr[m], bk[m]
            res[f"g{W}"] = vv.mean() if len(vv) else np.nan; res[f"n{W}"] = len(vv)
            res[f"h{W}"] = np.array([vv[hh == h].mean() if (hh == h).sum() >= 3 else np.nan for h in range(24)])
            res[f"b{W}"] = np.array([vv[bb == b].mean() if (bb == b).sum() >= 3 else np.nan for b in range(5)])
        out[d] = res
    return out

def shifts(B, hour, sgn):
    """Anchor shift vs the global 7-day bias for each arm."""
    g = B["g7"]
    h7 = B["h7"][hour]; h14 = B["h14"][hour]; b14 = B["b14"][blk(hour)]
    s = {"HB7": (h7 - g) if np.isfinite(h7) else 0.0, "HB14": (h14 - g) if np.isfinite(h14) else 0.0}
    x = (b14 - g) if np.isfinite(b14) else 0.0
    s["SIDE14"] = x if sgn * x > 0 else 0.0
    return s

ARMS = ("HB7", "HB14", "SIDE14")
KS = (0.0087, 0.02, 0.028)

def stats(daily: pd.DataFrame, arm: str, k: float):
    x = daily[f"{arm}@{k}"] - daily[f"BASE@{k}"]; n = len(x)
    t = x.mean() / (x.std(ddof=1) / np.sqrt(n)) if n > 2 and x.std() > 0 else np.nan
    mo = x.groupby(x.index.str[:7]).sum()
    return dict(n=n, base=daily[f"BASE@{k}"].mean(), d=x.mean(), t=t, ex5=x.sort_values().iloc[:-5].sum(),
                mp=int((mo > 0).sum()), mm=int((mo < 0).sum()))
