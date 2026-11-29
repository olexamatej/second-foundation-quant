"""A1: leaderboard gap vs top-5 since 2025-08-02 and implied MW exposure per hour block.
Reads research/sf60_a1/data/teamday_*.json (fetch.sh). Output: out/gap_week.csv, out/expo.csv, stdout tables."""
import glob, json, os, datetime as dt
import numpy as np, pandas as pd

H = os.path.dirname(os.path.abspath(__file__))
BLOCKS = {"b00_05": range(0, 6), "b06_07": range(6, 8), "b08_14": range(8, 15), "b15_18": range(15, 19), "b19_23": range(19, 24)}
START = "2025-08-02"


def load():
    rows, hrs = [], []
    for f in sorted(glob.glob(f"{H}/data/teamday_*.json")):
        d = json.load(open(f))
        if not d.get("complete") or d["day"] < "2025-01-01":
            continue
        for t in d["teams"]:
            rows.append((d["day"], t["team_name"], t["pnl_eur"], t["is_us"]))
        for h in d["hours"]:
            hrs.append((d["day"], h["hour_utc"], h["spread_eur_mwh"], h["our_net_mwh"]))
    P = pd.DataFrame(rows, columns=["day", "team", "pnl", "us"])
    Hh = pd.DataFrame(hrs, columns=["day", "hour", "s", "our"])
    return P, Hh


def main():
    P, Hh = load()
    us = P[P.us].team.iloc[0]
    W = P.pivot_table(index="day", columns="team", values="pnl")
    S = Hh.pivot_table(index="day", columns="hour", values="s")
    O = Hh.pivot_table(index="day", columns="hour", values="our")
    W = W[W.index >= START]; S = S.loc[W.index]; O = O.loc[W.index]
    tot = W.sum().sort_values(ascending=False)
    top5 = [t for t in tot.index if t != us][:5]
    print("days", len(W), W.index[0], W.index[-1]); print("top5 since", START, (tot[top5] / 1e3).round(0).to_dict(), "us", round(tot[us] / 1e3))
    g = pd.DataFrame({"us": W[us], "top5": W[top5].mean(1), "best": W.drop(columns=[us]).max(1)})
    g["gap"] = g.top5 - g.us
    g["wk"] = pd.to_datetime(g.index).to_period("W-SUN").astype(str)
    wk = g.groupby("wk").agg(n=("gap", "size"), us=("us", "sum"), top5=("top5", "sum"), gap=("gap", "sum")) / [1, 1e3, 1e3, 1e3]
    wk["n"] = wk.n * 1  # already count
    print("\nweekly k€ (top5 mean − us)\n", wk.round(0).to_string())
    print("\nworst gap days\n", (g.sort_values("gap", ascending=False).head(12)[["us", "top5", "gap"]] / 1e3).round(0).to_string())
    g.to_csv(f"{H}/out/gap_day.csv"); wk.to_csv(f"{H}/out/gap_week.csv")
    # block spread sums
    X = pd.DataFrame({b: S[list(hs)].sum(1) for b, hs in BLOCKS.items()})
    ourB = pd.DataFrame({b: (O[list(hs)] * S[list(hs)]).sum(1) for b, hs in BLOCKS.items()})  # our realised PnL per block
    ourMW = pd.DataFrame({b: O[list(hs)].mean(1) for b, hs in BLOCKS.items()})
    per = pd.Series(pd.to_datetime(X.index).strftime("%m"), index=X.index)
    per = per.where(~per.isin(["08"]), "08").map(lambda m: {"08": "Aug", "09": "Sep", "10": "Oct"}[m])
    out = []
    for p in ["Aug", "Sep", "Oct"]:
        idx = per[per == p].index
        Xi = X.loc[idx].values
        for t in top5 + [us]:
            y = W.loc[idx, t].values
            # ridge-lite: least squares with small ridge (λ) to stabilise 5 params on ~20-30 days
            lam = 1e3 * len(idx)
            beta = np.linalg.solve(Xi.T @ Xi + lam * np.eye(5), Xi.T @ y)
            r2 = 1 - ((y - Xi @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
            out.append(dict(per=p, team=t[:14], r2=round(r2, 2), **{b: round(v, 0) for b, v in zip(BLOCKS, beta)}))
        out.append(dict(per=p, team="US actual MW", r2=np.nan, **ourMW.loc[idx].mean().round(0).to_dict()))
    E = pd.DataFrame(out)
    print("\nimplied MW per block (β of daily PnL on Σspread in block; + = long)\n", E.to_string(index=False))
    E.to_csv(f"{H}/out/expo.csv", index=False)
    # block contribution: what would top5-avg implied exposure earn vs ours, per block per month
    print("\nour realised PnL by block, k€\n", (ourB.groupby(per).sum() / 1e3).round(0).to_string())
    print("\nfull-buy (60MW) PnL by block, k€\n", (60 * X.groupby(per).sum() / 1e3).round(0).to_string())
    print("\nmean block spread €/MWh/h\n", (X.groupby(per).sum() / pd.Series({b: len(h) for b, h in BLOCKS.items()}) / X.groupby(per).size().values[:, None]).round(1).to_string())
    # correlation of daily gap with block spread sums
    print("\ncorr(gap, Σs_block) by month\n", pd.DataFrame({p: X.loc[per == p].corrwith(g.gap.loc[per == p]) for p in ["Aug", "Sep", "Oct"]}).round(2).to_string())


if __name__ == "__main__":
    main()
