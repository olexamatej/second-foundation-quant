"""Leaders at 60 MW: daily PnL of top teams vs benchmarks, identical-PnL clusters, proxy-rule fit with OOS check.

Data: research/leaders60/data/ (GET-only dashboard fetch via fetch.sh, not in git).
  uv run python -I research/leaders60/leaders.py              # tables -> stdout, out/*.csv
  uv run python -I research/leaders60/leaders.py --self-check # benchmarks recomputed from hourly spreads must equal
                                                               # dashboard benchmarks and every team PnL that is
                                                               # bitwise equal to full-buy/full-sell -> PASS/FAIL
Benchmarks per day (cap C): full_buy = C·Σs_h, full_sell = −full_buy, hourly_bias = C·(Σ_{6..16} s − Σ_{20..23} s)
(dashboard/teams_analysis.py), oracle = C·Σ|s_h|, lag1 = sign(Σ s_h of D−1 00–11 UTC)·full_buy.
"""
from __future__ import annotations

import glob
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

H = Path(__file__).resolve().parent
D = H / "data"
OUT = H / "out"
US = "bahnaci.cz"
LEAD = ["gex", "aLLMighty aLLMonds", "Gaians", "Margin Call Me", "Els Quantre Fantàstics", "Bazar"]
HB_BUY, HB_SELL = list(range(6, 17)), list(range(20, 24))


def load():
    T = json.loads((D / "teams_all.json").read_text())
    names = {t["team_id"]: t["team_name"] for t in T["teams"]}
    P = pd.DataFrame([(d["day"], names.get(k, k), v) for d in T["daily"] for k, v in (d.get("published_pnl_eur") or {}).items()],
                     columns=["day", "t", "p"]).pivot(index="day", columns="t", values="p")
    B = pd.DataFrame([{k: d.get(k) for k in ("day", "cap_mw", "settled_hours", "full_buy_eur", "full_sell_eur",
                                              "hourly_bias_eur", "oracle_eur", "regime")} for d in T["daily"]]).set_index("day")
    S, U = {}, {}
    for f in sorted(glob.glob(str(D / "teamday_*.json"))):
        d = json.loads(Path(f).read_text())
        s, u = np.full(24, np.nan), np.full(24, np.nan)
        for h in d.get("hours") or []:
            if h.get("spread_eur_mwh") is not None:
                s[h["hour_utc"]] = h["spread_eur_mwh"]; u[h["hour_utc"]] = h.get("our_net_mwh") or 0.0
        S[d["day"]], U[d["day"]] = s, u
    M, Un = pd.DataFrame(S).T.sort_index(), pd.DataFrame(U).T.sort_index()
    return P, B, M, Un


def bench(M: pd.DataFrame, cap: pd.Series) -> pd.DataFrame:
    c = cap.reindex(M.index)
    fb = c * M.sum(axis=1)
    am1 = M.loc[:, :11].sum(axis=1).shift(1)
    return pd.DataFrame({"full_buy": fb, "full_sell": -fb,
                         "hourly_bias": c * (M[HB_BUY].sum(axis=1) - M[HB_SELL].sum(axis=1)),
                         "oracle": c * M.abs().sum(axis=1), "lag1": np.sign(am1).fillna(0) * fb, "am1": am1})


def days60(B):
    return B.index[(B.cap_mw == 60) & (B.settled_hours == 24)]


def clusters(P, day, tol=0.0):
    v = P.loc[day].dropna()
    g = v.groupby(v.round(6)).apply(lambda s: sorted(s.index))
    return {float(k): l for k, l in g.items() if len(l) > 1}


def self_check() -> int:
    P, B, M, Un = load()
    w = days60(B)
    X = bench(M, B.cap_mw)
    ok = True
    for col, dcol in (("full_buy", "full_buy_eur"), ("full_sell", "full_sell_eur"), ("hourly_bias", "hourly_bias_eur"),
                      ("oracle", "oracle_eur")):
        err = (X.loc[w, col] - B.loc[w, dcol]).abs().max()
        good = err < 1e-6
        ok &= good
        print(f"{'PASS' if good else 'FAIL'} {col:12s} vs dashboard on {len(w)} 60MW days, max|err|={err:.2e}")
    n = bad = 0
    for d in w:
        for t, y in P.loc[d].dropna().items():
            for col in ("full_buy", "full_sell"):
                # a team that bitwise equals the dashboard benchmark must equal our recomputed one
                if y == B.loc[d, col + "_eur"] or abs(y - X.loc[d, col]) < 1e-6:
                    n += 1
                    bad += not (abs(y - X.loc[d, col]) < 1e-6)
    good = n > 0 and bad == 0
    ok &= good
    print(f"{'PASS' if good else 'FAIL'} {n} team-days at exactly full buy/sell reproduced from hourly spreads, {bad} mismatches")
    cl = sum(len(clusters(P, d)) > 0 for d in w)
    cb = sum(any(abs(k - X.loc[d, 'full_buy']) < 1e-3 or abs(k + X.loc[d, 'full_buy']) < 1e-3 for k in clusters(P, d)) for d in w)
    print(f"INFO {cl} of {len(w)} days with identical-PnL clusters, {cb} of them at full buy/sell")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def proxy_pos(M, Un, side, beta, gamma, hbmode):
    """per-MW position day x hour: clip(side + beta·hb_h + gamma·sign(our_h), −1, 1)."""
    if hbmode == "static":
        hb = pd.DataFrame(0.0, index=M.index, columns=M.columns); hb[HB_BUY] = 1.0; hb[HB_SELL] = -1.0
    else:  # trailing hourly mean, gate-legal (D−2 back), N days
        N = int(hbmode[1:])
        hb = np.sign(M.shift(2).rolling(N, min_periods=3).mean()).fillna(0.0)
    P = np.repeat(side.values[:, None], 24, axis=1) + beta * hb.values + gamma * np.sign(Un.reindex(M.index).fillna(0).values)
    return pd.DataFrame(np.clip(P, -1, 1), index=M.index, columns=M.columns)


def sides(M):
    am1 = M.loc[:, :11].sum(axis=1).shift(1)
    full = M.sum(axis=1)
    out = {"none": pd.Series(0.0, index=M.index), "buy": pd.Series(1.0, index=M.index), "sell": pd.Series(-1.0, index=M.index)}
    for c in (-400, -200, 0, 200, 400):
        out[f"am1{c:+d}"] = np.sign(am1 + c).fillna(0)
    for N in (3, 7, 14):  # trailing daily drift, gate-legal: D−2..D−N−1 full + D−1 morning
        out[f"drift{N}"] = np.sign(full.shift(2).rolling(N, min_periods=2).sum() + am1).fillna(0)
    return out


def fit(P, B, M, Un, team, w, split):
    S = sides(M)
    rows = []
    for (sn, s), beta, gamma, hbm in itertools.product(S.items(), (0, 0.5, 1), (0, 0.5, 1), ("static", "r14", "r28")):
        if beta == 0 and hbm != "static":
            continue
        pos = proxy_pos(M, Un, s, beta, gamma, hbm)
        x = 60 * (pos * M.fillna(0)).sum(axis=1)
        y = P[team]
        a, b = w[w < split], w[w >= split]
        rows.append(dict(team=team, side=sn, beta=beta, gamma=gamma, hb=hbm, corr_in=y[a].corr(x[a]), corr_oos=y[b].corr(x[b]),
                         corr_all=y[w].corr(x[w]), proxy_k=x[w].sum() / 1e3, team_k=y[w].sum() / 1e3))
    return pd.DataFrame(rows)


def main():
    P, B, M, Un = load()
    w = days60(B)
    X = bench(M, B.cap_mw)
    OUT.mkdir(exist_ok=True)
    T = pd.DataFrame({k: X.loc[w, k] / 1e3 for k in ("full_buy", "hourly_bias", "oracle", "lag1")})
    for t in LEAD + [US]:
        T[t[:8]] = P.loc[w, t] / 1e3
    fb = X.loc[w, "full_buy"]
    T["nBuy"] = [(P.loc[d].dropna() - fb[d]).abs().lt(1e-3).sum() for d in w]
    T["nSell"] = [(P.loc[d].dropna() + fb[d]).abs().lt(1e-3).sum() for d in w]
    T["regime"] = B.regime[w]
    pd.set_option("display.width", 250)
    print(T.round(1).to_string())
    print("\nsum k EUR:", T.drop(columns="regime").sum().round(0).to_dict())
    T.to_csv(OUT / "daily60.csv")
    for d in w:
        c = clusters(P, d)
        if c:
            print(d, {round(k / 1e3, 1): [x[:10] for x in l] for k, l in c.items()})
    split = w[len(w) // 2]
    F = pd.concat([fit(P, B, M, Un, t, w, split) for t in LEAD + [US]])
    F.to_csv(OUT / "fit60.csv", index=False)
    print(f"\nproxy fit (in < {split} <= OOS), best in-sample corr per team:")
    for t, g in F.groupby("team", sort=False):
        print(g.sort_values("corr_in", ascending=False).head(3).round(2).to_string(index=False, header=t == LEAD[0]))


if __name__ == "__main__":
    sys.exit(self_check() if "--self-check" in sys.argv else main())
