"""Leaders' implied side on one-sided days (pnl / full-buy, ≈ mean position as share of cap) vs gate-known features."""
import pandas as pd, numpy as np
from load import teams, US
P, B = teams(); P = P.astype(float)
F = pd.read_csv("out_brief_features.csv", index_col=0); X = pd.read_csv("out_features.csv", index_col=0)
F = F.join(X[["am1", "full2", "us_net"]], how="left")
one = B.regime.isin(["one_sided_buy", "one_sided_sell"]) & (B.cap_mw == 60)
fb = -B.full_sell_eur.astype(float)
S = pd.DataFrame({t[:8]: (P[t] / fb)[one] for t in ["gex", "Gaians", "fritezovane opice", "Els Quantre Fantàstics", "aLLMighty aLLMonds", US]})
S = S.clip(-1.2, 1.2)
print("mean implied side on one-sided 60MW days:", S.mean().round(2).to_dict())
print("corr of implied sides between teams:"); print(S.corr().round(2))
Z = S.join(F, how="left")
feats = ["am1", "full2", "us_net", "a_solar", "d_wind", "a_wind", "a_load", "d_load", "resid", "a_resid", "wd_sat"]
print(Z[S.columns].apply(lambda s: Z[feats].corrwith(s)).round(2))
# lagged leader side persistence: does side(D) follow realised side of D-2 / or regime run?
# what leaders add beyond our side: residual of leader side on ours
print("\nresidual (leader side − β·our side) vs features; also realised-side corr of the residual")
real = np.sign(fb[one])
for t in S.columns[:-1]:
    y, x = S[t], S[US[:8]]; b = np.polyfit(x, y, 1); r = y - np.polyval(b, x)
    print(t, "beta", b.round(2), "resid·realised corr", round(r.corr(real), 2), {f: round(r.corr(Z[f]), 2) for f in ["am1", "a_load", "a_solar", "a_wind", "a_resid", "full2"]})
print("realised side vs features (one-sided 60MW):", {f: round(real.corr(Z[f]), 2) for f in ["am1", "a_load", "a_solar", "a_wind", "a_resid", "full2", "us_net"]})
