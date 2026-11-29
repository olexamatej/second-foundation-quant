"""(a) Do forecast features explain leaders' decoded direction beyond sign(Ŝ)? re4 panel (decoded q, our Ŝ) + live fc feats.
Day-grouped 5-fold logistic: base=[Ŝ] (+re4 public set), vs +forecast features. Also: on hours where leader opposes sign(Ŝ),
do fc features predict that flip, and is the flip profitable."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
ROOT = Path(__file__).resolve().parents[2]
FC = ["solar_lvl","wind_lvl","load_lvl","res_lvl","wind_d9","res_d9","res_d17","res_dod","res_anom","wind_anom"]
PUB = ["shat","m010","lag_h","tr3","tr7","tr14","da1","da1m","vol1","ddA","hsin","hcos","wkend"]
P = pd.read_parquet(ROOT/"research/sf_re_re4/out/panel.parquet")
P["t"] = pd.to_datetime(P.day).dt.tz_localize("UTC") + pd.to_timedelta(P.h, "h")
lf = pd.read_parquet(ROOT/"data/live_forecasts/live_feat.parquet")[FC]
P = P.join(lf, on="t").dropna(subset=["shat"] + FC + PUB)
P = P[P.q != 0]; P["y"] = (P.q > 0).astype(int)
def cv(d, cols):
    g = d.day.to_numpy(); X = d[cols].to_numpy(); y = d.y.to_numpy(); acc = np.zeros(len(d))
    for tr, te in GroupKFold(5).split(X, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=500)).fit(X[tr], y[tr]); acc[te] = m.predict(X[te]) == y[te]
    return acc
rows = []
for team, d in P.groupby("team"):
    if d.day.nunique() < 25: continue
    d = d.reset_index(drop=True)
    a0 = (np.sign(d.shat) == np.sign(d.q)).astype(float)
    a1 = cv(d, ["shat"]); a2 = cv(d, ["shat"] + FC); a3 = cv(d, PUB); a4 = cv(d, PUB + FC)
    # paired day-level t of accuracy gain (a4 - a3)
    dd = pd.Series(a4 - a3).groupby(d.day).mean(); t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd))
    opp = np.sign(d.shat) != np.sign(d.q)
    # among opposing hours: profit per MWh of the leader's trade, and fc-only predictability of the flip
    pnl_opp = (np.sign(d.q) * d.s)[opp].mean()
    flip = opp.astype(int); g = d.day.to_numpy(); X = d[FC + ["shat"]].to_numpy(); pr = np.zeros(len(d))
    for tr, te in GroupKFold(5).split(X, flip, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=500)).fit(X[tr], flip[tr]); pr[te] = m.predict_proba(X[te])[:, 1]
    from sklearn.metrics import roc_auc_score
    Xs = d[["shat"]].abs().to_numpy(); prs = np.zeros(len(d))
    for tr, te in GroupKFold(5).split(Xs, flip, g):
        m = LogisticRegression().fit(Xs[tr], flip[tr]); prs[te] = m.predict_proba(Xs[te])[:, 1]
    rows.append(dict(team=team, days=d.day.nunique(), n=len(d), acc_signS=a0.mean(), cv_S=a1.mean(), cv_S_fc=a2.mean(),
                     cv_pub=a3.mean(), cv_pub_fc=a4.mean(), t_gain_pubfc=t, opp_share=opp.mean(), opp_eur_per_mwh=pnl_opp,
                     auc_flip_absS=roc_auc_score(flip, prs), auc_flip_fc=roc_auc_score(flip, pr)))
R = pd.DataFrame(rows).round(3); print(R.to_string(index=False)); R.to_csv(ROOT/"research/sf_r2_fc/leaders.csv", index=False)
