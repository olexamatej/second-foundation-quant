"""Crowd flow predictability (read-only). Input: live_impact cache/live_hours.csv (other thread's GET cache).
others = team_net - own_net (all teams' filled net DA MW, our own fill removed)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
CSV = ROOT / "research/scripts/live_impact/cache/live_hours.csv"
HIST = next((ROOT / "data/history").glob("*/"))

def load():
    df = pd.read_csv(CSV, parse_dates=["delivery_start"]).set_index("delivery_start").sort_index()
    df["others"] = df.team_net - df.own_net
    df["others_lim"] = df.team_net_lim - df.own_net
    df["h"] = df.index.hour
    df["d"] = pd.to_datetime(df.day)
    return df

def hist_hour_mean():
    ph = pd.concat(pd.read_parquet(f) for f in sorted(HIST.glob("prices_hourly/2024-*.parquet")))
    ph = ph.dropna(subset=["spread_eur_mwh"])
    t = pd.to_datetime(ph["delivery_utc"] if "delivery_utc" in ph else ph.index)
    return ph.groupby(t.dt.hour if hasattr(t, "dt") else t.hour).spread_eur_mwh.mean()

def piv(df, col):
    return df.pivot_table(index="d", columns="h", values=col)

def main():
    df = load()
    hm = hist_hour_mean()
    print("days", df.day.nunique(), "hours", len(df))
    for col in ["others", "others_lim", "buy_cap_est"]:
        P = piv(df, col)
        S = piv(df, "spread")
        y = P.stack()
        rows = {}
        for lag in (1, 2):
            rows[f"same hour D-{lag}"] = P.shift(lag).stack()
            rows[f"day mean D-{lag}"] = P.shift(lag).mean(axis=1).reindex(P.index).pipe(lambda s: pd.DataFrame({h: s for h in P.columns})).stack()
            rows[f"spread same hour D-{lag}"] = S.shift(lag).stack()
        rows["expanding hour mean <=D-2"] = P.shift(2).expanding().mean().stack()
        rows["trailing 5d spread hour <=D-2"] = S.shift(2).rolling(5, min_periods=2).mean().stack()
        rows["hist 2024 hour-mean spread"] = pd.DataFrame({h: pd.Series(hm[h], index=P.index) for h in P.columns}).stack()
        print(f"\n== target {col}: mean {y.mean():.1f} sd {y.std():.1f}; day-mean share of var "
              f"{P.mean(axis=1).var() / y.var():.2f}; hour-mean share {P.mean(axis=0).var() / y.var():.2f}")
        for k, x in rows.items():
            j = pd.concat([y.rename("y"), x.rename("x")], axis=1).dropna()
            c = j.corr().iloc[0, 1]
            # walk-forward OOS R2 of y ~ a + b x, fit on days < D (needs >= 4 days)
            pr = []
            for d in sorted(j.index.get_level_values(0).unique())[4:]:
                tr = j[j.index.get_level_values(0) < d]; te = j[j.index.get_level_values(0) == d]
                b, a = np.polyfit(tr.x, tr.y, 1)
                pr.append(pd.Series(a + b * te.x, index=te.index))
            pr = pd.concat(pr); yy = j.y.loc[pr.index]
            base = pd.concat([pd.Series(j.y[j.index.get_level_values(0) < d].mean(), index=j.index[j.index.get_level_values(0) == d])
                              for d in sorted(j.index.get_level_values(0).unique())[4:]])
            r2 = 1 - ((yy - pr) ** 2).sum() / ((yy - base.loc[pr.index]) ** 2).sum()
            print(f"  {k:32s} n={len(j):3d} corr {c:+.2f}  OOS R2 vs expanding mean {r2:+.2f}")
    # direction: share of hours where others net > 0
    print("\nsign others>0 share", (df.others > 0).mean().round(2), "| corr(others, own_net)", df[["others", "own_net"]].corr().iloc[0, 1].round(2))
    print("corr(others, spread same hour realised)", df[["others", "spread"]].corr().iloc[0, 1].round(2),
          "| corr(others, pred fundamentals)", df[["others", "pred"]].corr().iloc[0, 1].round(2))
    print("\nhour profile others (mean, all days):\n", df.groupby("h").others.mean().round(0).to_string())
    print("hour profile cap est:\n", df.groupby("h").buy_cap_est.mean().round(0).values)

if __name__ == "__main__":
    main()
