"""Adaptation monitor at the 60 MW round limit (read-only; data from fetch.sh, run an.py first for P.pkl/Dd.pkl).
- Proxy PnL per rival from research/rival_proxy/out/fit_live.json (families c, d; same position rule as fit_live.pos_matrix),
  recomputed on dashboard hourly spreads; scaled by the day's cap.
- Per cap: EUR/MW/day for top teams, gap vs us, corr(team, proxy) on rolling windows.
- 60 MW scale signatures: pnl == -/+full_buy (full side at 60), == ±full_buy/3 (full side at 20 MW), identical clusters.
  uv run python -I research/rivals_60/an60.py
"""
import json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).parent; D = H / "data"
FIT = json.loads((H.parent / "rival_proxy/out/fit_live.json").read_text())
FULL = {"Els": "Els Quantre Fantàstics", "Mixstars": "Mixstars", "Pastikari": "Pastikari", "aLLMonds": "aLLMighty aLLMonds", "gex": "gex"}
US = "bahnaci.cz"


def hourly():
    S, U = {}, {}
    for f in sorted(D.glob("teamday_*.json")):
        d = json.loads(f.read_text())
        s = np.full(24, np.nan); u = np.full(24, np.nan)
        for h in d.get("hours") or []:
            if h.get("spread_eur_mwh") is not None:
                s[h["hour_utc"]] = h["spread_eur_mwh"]; u[h["hour_utc"]] = h.get("our_net_mwh") or 0.0
        S[d["day"]] = s; U[d["day"]] = u
    return pd.DataFrame(S).T, pd.DataFrame(U).T


def proxy(M, U, p):
    am = M.loc[:, :11].sum(axis=1).shift(1); full = M.sum(axis=1)
    K = p["w1"] * am
    for j in range(2, p["nd"] + 2):
        K = K + full.shift(j)
    side = np.sign(K + p["c"]).fillna(0.0)
    P = pd.DataFrame(np.repeat(side.values[:, None], 24, axis=1), index=M.index, columns=M.columns)
    if p["beta"]:
        P = P + p["beta"] * np.sign(M.shift(2).rolling(28, min_periods=10).mean()).fillna(0.0)
    if p["gamma"]:
        P = P + p["gamma"] * np.sign(U).fillna(0.0)
    return (P.clip(-1, 1) * M.fillna(0)).sum(axis=1)  # per MW


def main():
    P = pd.read_pickle(D / "P.pkl"); Dd = pd.read_pickle(D / "Dd.pkl")
    M, U = hourly(); M = M.loc[P.index]; U = U.loc[P.index]
    cap = Dd.cap; comp = Dd.complete.fillna(False).astype(bool)
    print("fetched", (D / "fetched_at.txt").read_text().strip(), "| last day", P.index[-1], "settled", Dd.settled.iloc[-1],
          "| days per cap", cap.value_counts().to_dict())
    X = pd.DataFrame(index=P.index)
    for s, t in FULL.items():
        for fam in ("c", "d"):
            X[f"{s}_{fam}"] = proxy(M, U, FIT[s][fam]["params"]) * cap
    top = (P.loc[comp].sum()).sort_values(ascending=False).index[:12]
    # windows: last 30 complete days at 20, all days at 60 (incl. partial last)
    w20 = cap[(cap == 20) & comp].index[-30:]
    w60 = cap[cap == 60].index
    w60c = [d for d in w60 if comp[d]]
    for lab, w in (("20MW last30", w20), ("60MW complete", w60c), ("60MW incl partial", list(w60))):
        if len(w) == 0:
            print(f"\n{lab}: no days yet"); continue
        c = cap[w]
        print(f"\n== {lab}: {len(w)} days {w[0]}..{w[-1]}")
        print("team | EUR/MW/day | − us | full-sell@cap full-buy@cap | @1/3 (20MW) | corr us")
        fb = Dd.fb[w]
        for t in top:
            y = P.loc[w, t]
            fs = np.isclose(y, -fb, rtol=3e-3, atol=5).sum(); fbb = np.isclose(y, fb, rtol=3e-3, atol=5).sum()
            third = np.isclose(y.abs(), fb.abs() / 3, rtol=3e-3, atol=5).sum()
            print(t[:20].ljust(20), round((y / c).mean(), 1), round(((y - P.loc[w, US]) / c).mean(), 1), fs, fbb, third,
                  round(y.corr(P.loc[w, US]), 2) if len(w) > 2 else "")
        if len(w) > 2:
            print("proxy corr:", {k: round(P.loc[w, FULL[k.split('_')[0]]].corr(X.loc[w, k]), 2) for k in X.columns})
            print("proxy vs actual EUR/MW/day:", {k: (round((X.loc[w, k] / c).mean(), 1), round((P.loc[w, FULL[k.split('_')[0]]] / c).mean(), 1)) for k in X.columns if k.endswith("_d")})
    # rolling 10d corr Mixstars vs proxy d over last 40 days
    r = P["Mixstars"].rolling(10).corr(X["Mixstars_d"]).iloc[-15:].round(2)
    print("\nrolling10 corr Mixstars~proxy_d:", r.to_dict())
    X.to_pickle(D / "proxy.pkl")


if __name__ == "__main__":
    main()
