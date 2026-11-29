"""(c) live: proxy book q = clip(Ŝ'/(2K0), ±60)·s (no impact, no ladder; as re4) for Ŝ' = Ŝ + k·z(res_dod), z scaled by
HISTORY SD. Live Ŝ from v2rb_shat logs (03-15..10-14). Same proxy on history for calibration vs the gate engine."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from resid import load_hist, load_live
K0 = 0.0195; F = sys.argv[1] if len(sys.argv) > 1 else "res_dod"; KS = [float(x) for x in sys.argv[2:]] or [-1, -2, -3]
H = load_hist(); L = load_live(); sd = H[F].std()
def proxy(d, name):
    d = d.dropna(subset=["s", "s_hat"]).copy(); d[F] = d[F].fillna(0); day = d.index.floor("D")
    b = (np.clip(d.s_hat / (2*K0), -60, 60) * d.s).groupby(day).sum(); out = []
    for k in KS:
        x = (np.clip((d.s_hat + k*d[F]/sd) / (2*K0), -60, 60) * d.s).groupby(day).sum() - b
        out.append(dict(set=name, k=k, days=len(x), delta_k=x.sum()/1e3, t=x.mean()/x.std()*np.sqrt(len(x)), ex_top5_k=(x.sum()-x.nlargest(5).sum())/1e3,
                        neg_quarters=int(((x.groupby(x.index.to_period("Q")).sum()) < 0).sum())))
    return out
R = pd.DataFrame(proxy(H, "hist proxy") + proxy(L, "live 2025 proxy") + proxy(L[L.index >= "2025-07-31"], "live 60MW proxy")).round(2)
print(R.to_string(index=False)); R.to_csv(Path(__file__).parent/f"live_proxy_{F}.csv", index=False)
