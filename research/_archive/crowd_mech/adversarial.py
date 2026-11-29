"""Adversarial controls for the rS ~ crowd-flow slope: model mis-scaling in live, regime of day D itself, sub-periods,
and an alternative (wrong-signal-proof) residual from our logged Ŝ.  uv run python -I research/crowd_mech/adversarial.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
import pandas as pd

import analyze as a

A = a.wx_frame("awx_*.json")
b = a.ols(a.design(A), A.spread.values)
L = a.wx_frame("wx_*.json")
L["pred"] = a.design(L) @ b
L["rS"] = L.spread - L.pred
L["t"] = pd.to_datetime(L.t, utc=True)
L = L.set_index("t")
L["s_hat"] = a.latest(a.D / "vm_v2rb_shat.jsonl", "s_hat").reindex(L.index)
L["rSb"] = L.spread - L.s_hat
d = L.groupby("day").agg(rS=("rS", "mean"), pred=("pred", "mean"), spread=("spread", "mean"), rSb=("rSb", "mean"),
                         absp=("pred", lambda x: np.mean(np.abs(x))))
dd = pd.read_csv(a.D / "daily.csv", index_col=0)[["Fc", "lag_sign", "lag_rS", "n_fs", "n_fb", "cap"]]
d = d.join(dd, how="inner").dropna(subset=["lag_rS"])
d["sgn_pred"] = np.sign(d.pred)


def reg(name, s, y, xs):
    s = s.dropna(subset=[y] + xs)
    X = np.column_stack([np.ones(len(s))] + [s[c].values for c in xs])
    bb, se = a.nw(X, s[y].values)
    print(f"{name:34s} n={len(s):3d} " + "  ".join(f"{c} {bb[i + 1]:+.4f}±{se[i + 1]:.4f}" for i, c in enumerate(xs)))


print("live: does the zero-team model mis-scale? rS ~ pred:", np.polyfit(d.pred, d.rS, 1).round(4))
reg("rS ~ Fc + lag + pred", d, "rS", ["Fc", "lag_sign", "lag_rS", "pred"])
reg("rS ~ Fc + lag + pred + sgn(pred)", d, "rS", ["Fc", "lag_sign", "lag_rS", "pred", "sgn_pred"])
reg("rS ~ Fc + lag + spread_D (bad ctrl)", d, "rS", ["Fc", "lag_sign", "lag_rS", "spread"])
for lo, hi in [("2025-01-01", "2025-03-01"), ("2025-03-01", "2025-04-15"), ("2025-04-15", "2025-07-01"), ("2025-07-01", "2099")]:
    s = d[(d.index >= lo) & (d.index < hi)]
    if len(s) > 15 and s.Fc.std() > 0:
        reg(f"rS ~ Fc + lag  [{lo}..{hi})", s, "rS", ["Fc", "lag_sign", "lag_rS"])
# only lag-1 sign variation removed: compare within same lag sign
for sg in (-1, 1):
    reg(f"rS ~ Fc  | lag_sign={sg:+d}", d[d.lag_sign == sg], "rS", ["Fc", "lag_rS"])
reg("bot residual spread−Ŝ ~ Fc + lag", d, "rSb", ["Fc", "lag_sign"])
d["lag_spread"] = d.spread.shift(1)
d["lag2_spread"] = d.spread.shift(2)
reg("rS ~ Fc + lag sign/level/D−2 + lag_rS", d, "rS", ["Fc", "lag_sign", "lag_spread", "lag2_spread", "lag_rS"])
reg("rS ~ n_fs + n_fb + lag level (EUR/team)", d, "rS", ["n_fs", "n_fb", "lag_spread", "lag2_spread", "lag_rS"])
