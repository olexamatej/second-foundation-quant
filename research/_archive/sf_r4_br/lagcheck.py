"""Is the lag1 overlay's sign a crowd signal? net vs recent_y12 and vs lag1 increment, by phase; implied slope b_fund − K·c1."""
import numpy as np, pandas as pd
K = 0.029
d = pd.read_parquet("out/decomp.parquet")
day = d.index.floor("D")
y12 = d.spread[d.index.hour < 12].groupby(d.index[d.index.hour < 12].floor("D")).mean()
d["ry12"] = (day - pd.Timedelta(days=1)).map(y12); d["inc_lag1"] = d.s_v2r - d.s_v2
for ph, g in d.dropna(subset=["ry12"]).groupby("ph"):
    X = np.column_stack([np.ones(len(g)), g.s_v2, g.inc_lag1]); b, *_ = np.linalg.lstsq(X, g.net.to_numpy(), rcond=None)
    c1 = np.cov(g.s_final, g.net)[0, 1] / g.s_final.var(); bf = np.cov(g.s_final, g.fund)[0, 1] / g.s_final.var(); bs = np.cov(g.s_final, g.spread)[0, 1] / g.s_final.var()
    bl = lambda y: np.cov(g.inc_lag1, y)[0, 1] / g.inc_lag1.var()
    print(f"{ph:15s} net per € s_v2 {b[1]:.1f} MW, per € lag1-inc {b[2]:.1f} MW | c1(net~Ŝ) {c1:.1f} | b_fund {bf:.2f} − K·c1 {K*c1:.2f} = {bf-K*c1:.2f} vs observed b_spread {bs:.2f}"
          f" | lag1-inc slope on fund {bl(g.fund):+.2f}, on spread {bl(g.spread):+.2f}")
