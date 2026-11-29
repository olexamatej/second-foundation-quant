"""Fit interpretable models of leaders' hourly sign/size on gate-known features (live 2025-05-16..10-15).

Inputs: out/q.parquet (decode_ext.py), /tmp/sfm/r_*.json (hourly spread, DA, DA volume),
/tmp/sfm/v2rb_shat.jsonl (our Ŝ), runs/live/v2rd_dhat.jsonl (our D̂). Day-grouped 5-fold CV.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEAMS = {"aLLMighty aLLMonds": "aLLMonds", "gex": "gex", "Els Quantre Fantàstics": "Els", "fritezovane opice": "opice",
         "nahé op(i)ce": "nahe_opice", "2Good2BeTrue": "2Good", "Mixstars": "Mixstars", "Gaians": "Gaians", "bahnaci.cz": "us"}

rows = []
for f in sorted(glob.glob("/tmp/sfm/r_*.json")):
    for d in json.load(open(f))["days"]:
        for r in d["rows"]:
            rows.append(dict(t=pd.Timestamp(r["delivery_utc"]), s=r["spread_eur_mwh"], da=r["day_ahead_price_eur_mwh"], vol=r["day_ahead_volume_mw"]))
M = pd.DataFrame(rows).drop_duplicates("t").set_index("t").sort_index().astype(float)
M["day"] = M.index.strftime("%Y-%m-%d"); M["h"] = M.index.hour
sh = pd.DataFrame([json.loads(l) for l in open("/tmp/sfm/v2rb_shat.jsonl")]); sh["t"] = pd.to_datetime(sh.delivery_utc)
dh = pd.DataFrame([json.loads(l) for l in open(ROOT / "runs/live/v2rd_dhat.jsonl")]); dh["t"] = pd.to_datetime(dh.delivery_utc)
M["shat"] = sh.drop_duplicates("t", keep="last").set_index("t").s_hat
M["dhat"] = dh.drop_duplicates("t", keep="last").set_index("t").d_hat

S = M.pivot(index="day", columns="h", values="s")  # day x hour spread
DA = M.pivot(index="day", columns="h", values="da"); VOL = M.pivot(index="day", columns="h", values="vol")
days = list(S.index)
F = []
for i, day in enumerate(days):
    if i < 15:
        continue
    p1 = days[i - 1]
    m010 = S.loc[p1, 0:10].mean()
    for h in range(24):
        # last known same-hour spread: D-1 for h<=10, D-2 otherwise (gate D-1 12:00, known to D-1 11:00)
        k = 1 if h <= 10 else 2
        col = S[h].iloc[:i - k + 1]
        F.append(dict(day=day, h=h, lag_h=col.iloc[-1], m010=m010, tr3=col.iloc[-3:].mean(), tr7=col.iloc[-7:].mean(),
                      tr14=col.iloc[-14:].mean(), da1=DA.loc[p1, h], vol1=VOL.loc[p1, h], ddA=DA.loc[p1, h] - DA.loc[days[i - 2], h], dvol=VOL.loc[p1, h] - VOL.loc[days[i - 2], h], da1m=DA.loc[p1].mean(),
                      dow=pd.Timestamp(day).day_of_week, s=S.loc[day, h]))
F = pd.DataFrame(F)
X0 = M.reset_index()[["day", "h", "shat", "dhat"]]
F = F.merge(X0, on=["day", "h"], how="left")

F["hsin"], F["hcos"] = np.sin(2 * np.pi * F.h / 24), np.cos(2 * np.pi * F.h / 24)
F["wkend"] = (F.dow >= 5).astype(float)
F["midday"] = F.h.between(8, 16).astype(float)

Q = pd.read_parquet(HERE / "out/q.parquet")
Q = Q[Q.team.isin(TEAMS)].assign(team=lambda x: x.team.map(TEAMS))
D = Q.merge(F, on=["day", "h"], how="inner")
print(len(Q), len(F), len(D), D[["shat","dhat","lag_h","tr14"]].notna().mean().to_dict(), Q.day.min(), F.day.min())
D = D.dropna(subset=["shat", "lag_h", "tr14", "ddA"])
# sanity: decoded q reproduces team PnL is implied by the decoder; check hit against spread
FEAT = ["lag_h", "m010", "tr3", "tr7", "tr14", "shat", "ddA", "dvol", "da1", "da1m", "vol1", "hsin", "hcos", "midday", "wkend"]
out = []
txt = []
for tm, g in D.groupby("team"):
    g = g[g.q.abs() > 1e-6].copy()
    if g.day.nunique() < 15:
        continue
    y = (g.q > 0).astype(int).to_numpy(); X = g[FEAT].to_numpy(); grp = g.day.to_numpy()
    pl = np.zeros(len(g)); pt = np.zeros(len(g)); ps = np.zeros(len(g))
    for tr, te in GroupKFold(5).split(X, y, grp):
        lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000)).fit(X[tr], y[tr]); pl[te] = lr.predict(X[te])
        dt = DecisionTreeClassifier(max_depth=3, min_samples_leaf=40).fit(X[tr], y[tr]); pt[te] = dt.predict(X[te])
        ps[te] = (g.shat.to_numpy()[te] > 0)
    lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000)).fit(X, y)
    coef = dict(zip(FEAT, lr[-1].coef_[0]))
    pi = permutation_importance(lr, X, y, n_repeats=5, random_state=0).importances_mean
    dt = DecisionTreeClassifier(max_depth=3, min_samples_leaf=40).fit(X, y)
    txt.append(f"## {tm}\n" + export_text(dt, feature_names=FEAT))
    s = g.s.to_numpy(); cap = g.cap.to_numpy(); sgn = np.sign(g.q.to_numpy())
    act = (g.q * g.s).groupby(g.day).sum()
    rep = lambda p: pd.Series((2 * p - 1) * cap * s, index=g.index).groupby(g.day).sum()  # noqa: E731
    rl, rt = rep(pl), rep(pt)
    single = {f: float(np.mean((g[f] > 0).astype(int) == y)) for f in ["lag_h", "m010", "tr3", "tr7", "tr14", "shat", "ddA"]}
    top = sorted(zip(FEAT, pi), key=lambda x: -x[1])[:5]
    out.append(dict(team=tm, days=g.day.nunique(), hours=len(g), long_share=y.mean(), full_size=np.mean(np.abs(g.q) >= g.cap - 1e-6),
                    hit=np.mean(sgn == np.sign(s)), acc_lr=np.mean(pl == y), acc_tree=np.mean(pt == y), acc_shat=np.mean(ps == y),
                    **{f"agr_{k}": v for k, v in single.items()},
                    pnl_act_k=act.sum() / 1e3, pnl_lr_k=rl.sum() / 1e3, pnl_tree_k=rt.sum() / 1e3,
                    corr_lr=np.corrcoef(act, rl)[0, 1], corr_tree=np.corrcoef(act, rt)[0, 1],
                    top_perm=" ".join(f"{k}:{v:.3f}" for k, v in top),
                    coef=" ".join(f"{k}{v:+.2f}" for k, v in sorted(coef.items(), key=lambda x: -abs(x[1]))[:6])))
R = pd.DataFrame(out).set_index("team")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_colwidth", 90)
print(R.drop(columns=["top_perm", "coef"]).round(3).to_string())
print(R[["top_perm", "coef"]].to_string())
(HERE / "out").mkdir(exist_ok=True)
R.to_csv(HERE / "out/fit.csv"); (HERE / "out/trees.txt").write_text("\n".join(txt))
F.to_parquet(HERE / "out/feat.parquet"); D.to_parquet(HERE / "out/panel.parquet")
