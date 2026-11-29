"""Leaders @60 MW at hour level: decoded q_h (orders_decode/batch.json) vs gate-time features.

  nice -n 19 uv run python -I research/sf60_leaders/hourly.py
Inputs (not in git): data/orders_decode/batch.json, research/leaders60/data/{teamday_*,teams_all}.json
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

R = Path(__file__).resolve().parents[2]
L = ["aLLMighty aLLMonds", "gex", "Gaians", "Els Quantre Fantàstics"]
US = "bahnaci.cz"

def spreads():
    S, U, DA = {}, {}, {}
    for f in sorted(glob.glob(str(R / "research/leaders60/data/teamday_*.json"))):
        d = json.loads(Path(f).read_text())
        s, u, a = (np.full(24, np.nan) for _ in range(3))
        for h in d.get("hours") or []:
            i = h["hour_utc"]
            if h.get("spread_eur_mwh") is not None:
                s[i] = h["spread_eur_mwh"]; u[i] = h.get("our_net_mwh") or 0.0
            if h.get("day_ahead_price_eur_mwh") is not None: a[i] = h["day_ahead_price_eur_mwh"]
        S[d["day"]], U[d["day"]], DA[d["day"]] = s, u, a
    f = lambda X: pd.DataFrame(X).T.sort_index()
    return f(S), f(U), f(DA)

def published():
    T = json.loads((R / "research/leaders60/data/teams_all.json").read_text())
    names = {t["team_id"]: t["team_name"] for t in T["teams"]}
    P = pd.DataFrame([(d["day"], names.get(k, k), v) for d in T["daily"] for k, v in (d.get("published_pnl_eur") or {}).items()],
                     columns=["day", "t", "p"]).pivot(index="day", columns="t", values="p")
    cap = pd.Series({d["day"]: d.get("cap_mw") for d in T["daily"]})
    return P, cap

def decoded():
    b = json.loads((R / "data/orders_decode/batch.json").read_text())
    return {(r["team"], r["day"]): np.array(r["q"]) for r in b if r.get("q") is not None}

def features(S, U, DA):
    f = pd.DataFrame(index=S.index)
    f["am1"] = S.loc[:, :11].sum(axis=1).shift(1)          # D-1 00-11 UTC (known before gate)
    f["d2"] = S.sum(axis=1).shift(2)                        # D-2 full day
    f["ew7"] = S.mean(axis=1).shift(2).ewm(halflife=7).mean()  # level drift, D-2 and older
    f["da1"] = DA.mean(axis=1).shift(1)                     # D-1 DA level (published D-2 noon)
    f["dachg"] = DA.mean(axis=1).shift(1) - DA.mean(axis=1).shift(2)
    f["our"] = U.sum(axis=1)                                # our net (our gate-time Ŝ decision)
    f["dow"] = pd.to_datetime(f.index).dayofweek
    return f

def main():
    S, U, DA = spreads(); P, cap = published(); Q = decoded(); F = features(S, U, DA)
    days60 = [d for d in S.index if cap.get(d) == 60 and not np.isnan(S.loc[d]).any()]
    rows = []
    for t in L + [US]:
        for d in S.index:
            q = Q.get((t, d))
            c = cap.get(d)
            if c not in (20, 60) or np.isnan(S.loc[d]).any() or d < "2025-07-15": continue
            p = P.loc[d, t] if d in P.index and t in P.columns else np.nan
            fb = c * S.loc[d].sum()
            r = dict(team=t, day=d, cap=c, pnl=p, fb=fb, beta=p / fb if abs(fb) > 1 else np.nan,
                     dec=q is not None)
            if q is not None:
                r.update(net=q.sum() / c, nbuy=(q > 0).sum(), nsell=(q < 0).sum(), nflat=(q == 0).sum(),
                         flips=int((np.diff(np.sign(q)) != 0).sum()),
                         side_am=np.sign(q[:12].sum()), side_pm=np.sign(q[12:].sum()),
                         corr_s=np.corrcoef(q, S.loc[d])[0, 1] if q.std() > 0 else np.nan)
            r.update(F.loc[d].to_dict())
            rows.append(r)
    X = pd.DataFrame(rows)
    out = Path(__file__).parent / "out"; out.mkdir(exist_ok=True)
    X.to_csv(out / "leader_days.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 400)
    for t in L + [US]:
        x = X[(X.team == t) & (X.cap == 60)]
        print(f"\n=== {t} 60MW days {len(x)}, decoded {x.dec.sum()}  sumPnL {x.pnl.sum()/1e3:.0f}k  mean beta {x.beta.median():.2f}")
        print(x[["day", "pnl", "fb", "beta", "net", "nbuy", "nsell", "nflat", "flips", "side_am", "side_pm", "am1", "d2", "ew7", "da1", "our"]]
              .round(2).to_string(index=False))
    # weekly beta trend Jun..Aug via published (regression on full_buy per 7d window)
    print("\n=== rolling 10-day beta (published pnl on full_buy) ===")
    allS = S.dropna(); fbs = allS.sum(axis=1) * cap.reindex(allS.index)
    for t in L + [US]:
        p = P[t].reindex(allS.index)
        b = []
        for i in range(10, len(allS) + 1, 5):
            y, x = p.iloc[i - 10:i], fbs.iloc[i - 10:i]
            b.append((allS.index[i - 1], float((x * y).sum() / (x * x).sum())))
        print(t[:10].ljust(10), " ".join(f"{d[5:]}:{v:+.2f}" for d, v in b if d >= "2025-06-01"))
    # predictors of decoded daily side (60 MW + 20 MW July)
    print("\n=== sign agreement of decoded daily net side with gate features (all decoded days >=07-15) ===")
    for t in L + [US]:
        x = X[(X.team == t) & X.dec & (X.net.abs() > 2)]
        s = np.sign(x.net)
        res = {k: float((np.sign(x[k]) == s).mean()) for k in ["am1", "d2", "ew7", "dachg", "our"]}
        res["buy"] = float((s > 0).mean())
        res["n"] = len(x)
        print(t[:12].ljust(12), {k: round(v, 2) for k, v in res.items()})
    # hour profile of decoded q at 60 MW
    print("\n=== mean decoded q_h/cap by hour, 60 MW days ===")
    for t in L + [US]:
        qs = [Q[(t, d)] / 60 for d in days60 if (t, d) in Q]
        if qs: print(t[:12].ljust(12), len(qs), " ".join(f"{v:+.1f}" for v in np.mean(qs, axis=0)))
    print("spread mean    ", " ".join(f"{v:+.0f}" for v in S.loc[days60].mean()))

if __name__ == "__main__":
    main()
