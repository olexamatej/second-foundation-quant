"""Read-only drift check: live 2025 vs 2023-2024 history. No API calls; reads local caches only."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
HIST = next((ROOT / "data/history").glob("bf318d54*/"))
LIVE = ROOT / "research/scripts/live_impact/cache/live_hours.csv"
W = {"solar": (0.366, 0.069, 0.377, 0.188), "wind": (0.664, 0.212, 0.054, 0.070), "load": (.25, .25, .25, .25)}
ACT = {"solar": "solar_mw", "wind": "wind_mw", "load": "demand_mw"}


def load():
    h = pd.concat(pd.read_parquet(f) for f in sorted(HIST.glob("prices_hourly/*.parquet")))
    h = h.dropna(subset=["spread_eur_mwh"]).copy()
    h["t"] = pd.to_datetime(h.delivery_utc, utc=True)
    h["spread"] = h.spread_eur_mwh
    l = pd.read_csv(LIVE)
    l["t"] = pd.to_datetime(l.delivery_start, utc=True)
    l = l.rename(columns={"settlement_price_eur_mwh": "realised_price_eur_mwh"})
    for d in (h, l):
        d["day"] = d.t.dt.floor("D"); d["hour"] = d.t.dt.hour; d["month"] = d.t.dt.month; d["year"] = d.t.dt.year
        for t, w in W.items():
            d[f"{t}_blend"] = sum(w[i] * d[f"{t}_forecaster_{i+1}"] for i in range(4))
        d["dS"] = d.solar_mw - d.solar_blend; d["dW"] = d.wind_mw - d.wind_blend
        d["dL"] = d.demand_mw - d.load_blend; d["dT"] = d.thermal_available_mw - d.thermal_announced_mw
    return h, l


def sets(h, l):
    jf = h.month.isin([1, 2])
    return {"hist all": h, "hist JF23": h[jf & (h.year == 2023)], "hist JF24": h[jf & (h.year == 2024)],
            "hist JF": h[jf], "live JF25": l}


def acf(x, k):
    x = np.asarray(x, float); return float(np.corrcoef(x[:-k], x[k:])[0, 1])


def daily(df):
    g = df.groupby("day")
    out = pd.DataFrame({"m": g.spread.mean(), "am": df[df.hour < 12].groupby("day").spread.mean(),
                        "pm": df[df.hour >= 12].groupby("day").spread.mean()})
    return out.asfreq("D")  # gaps -> NaN, so lags stay calendar-correct


def lagcorr(a, b):
    m = a.notna() & b.notna(); return float(np.corrcoef(a[m], b[m])[0, 1]), int(m.sum())


def sec1(S):
    rows = []
    for k, df in S.items():
        d = daily(df)
        m = d.m.dropna()
        r1 = lagcorr(d.m, d.m.shift(1))[0]; r2 = lagcorr(d.m, d.m.shift(2))[0]
        ram = lagcorr(d.m, d.am.shift(1))[0]  # D mean vs D-1 00-11 mean (gate-available)
        rows.append(dict(set=k, days=len(m), mean=m.mean(), sd=m.std(), ar1=r1, ar2=r2, r_Dm1_am=ram,
                         share_abs_gt30=(m.abs() > 30).mean(), share_gt30=(m > 30).mean(), share_lt_m30=(m < -30).mean(),
                         hourly_sd=df.spread.std()))
    return pd.DataFrame(rows).set_index("set")


def sec2(S):
    keys = ["hist JF23", "hist JF24", "live JF25"]
    t = pd.DataFrame({k: S[k].groupby("hour").spread.mean() for k in keys})
    sd = pd.DataFrame({f"sd {k}": S[k].groupby("hour").spread.std() for k in keys})
    return t.join(sd)


def sec3(S):
    rows = []
    for k in ["hist all", "hist JF", "live JF25"]:
        df = S[k]
        for t in W:
            for p in [f"forecaster_{i}" for i in range(1, 5)] + ["blend"]:
                c = f"{t}_{p}" if p != "blend" else f"{t}_blend"
                e = df[c] - df[ACT[t]]
                if t == "solar":
                    e = e[df[c] + df[ACT[t]] > 1]  # daylight only
                rows.append(dict(set=k, tech=t, prov=p.replace("forecaster_", "f"), bias=e.mean(), sd=e.std()))
    return pd.DataFrame(rows).pivot_table(index=["tech", "prov"], columns="set", values=["bias", "sd"]).round(0)


def implied_weights(df):
    """spread = a + sum_t (c_t*act_t - sum_i b_ti f_ti) + c_T dT  ->  w_ti = b_ti / c_t (normalised)."""
    cols, names = [], []
    for t in W:
        cols.append(df[ACT[t]]); names.append(f"{t}_act")
        for i in range(1, 5):
            cols.append(df[f"{t}_forecaster_{i}"]); names.append(f"{t}_f{i}")
    cols.append(df.dT); names.append("dT")
    A = np.c_[np.ones(len(df)), np.column_stack(cols)]
    b, *_ = np.linalg.lstsq(A, df.spread.values, rcond=None)
    b = dict(zip(["c"] + names, b))
    out = {}
    for t in W:
        c = b[f"{t}_act"]; w = np.array([-b[f"{t}_f{i}"] for i in range(1, 5)]) / c
        out[t] = (round(c, 4), np.round(w, 2), round(w.sum(), 2))
    return out


def sec4(S, h, l):
    X = ["dS", "dW", "dL", "dT"]
    A = np.c_[np.ones(len(h)), h[X].values]
    beta, *_ = np.linalg.lstsq(A, h.spread.values, rcond=None)
    out = {"beta_hist": dict(zip(["c"] + X, np.round(beta, 4)))}
    for k, df in S.items():
        A = np.c_[np.ones(len(df)), df[X].values]
        df = df.assign(res=df.spread.values - A @ beta)
        bl, *_ = np.linalg.lstsq(A, df.spread.values, rcond=None)
        dm = df.groupby("day").res.mean()
        tot = df.res.var(); between = dm.var()
        dd = df.groupby("day").res.mean().asfreq("D")
        out[k] = dict(refit=dict(zip(["c"] + X, np.round(bl, 4))), R2=1 - df.res.var() / df.spread.var(),
                      res_mean=df.res.mean(), res_sd=df.res.std(), day_res_sd=dm.std(),
                      between_share=between / tot, res_day_ar1=lagcorr(dd, dd.shift(1))[0])
        if k == "live JF25":
            df["res_am_lag"] = df.day.map((df[df.hour < 12].groupby("day").res.mean()).shift(1, freq="D"))
            out["live_df"] = df
    return beta, out


def main():
    h, l = load()
    S = sets(h, l)
    pd.set_option("display.width", 200)
    print("== 1 daily mean spread ==\n", sec1(S).round(3))
    print("\n== 2 hourly profile ==\n", sec2(S).round(1))
    print("\n== 3 forecast error (fcst-actual, MW) ==\n", sec3(S))
    for k in ["hist all", "hist JF", "live JF25"]:
        print("implied DA weights", k, implied_weights(S[k]))
    beta, o = sec4(S, h, l)
    print("\n== 4 spread ~ imbalance ==")
    for k, v in o.items():
        if k != "live_df": print(k, v)
    df = o["live_df"]
    # team flow and day-level resid
    dm = df.groupby("day")[["res", "team_net", "team_net_lim", "own_net", "spread"]].mean()
    for x in ["team_net", "team_net_lim"]:
        b = np.polyfit(dm[x], dm.res, 1); r = np.corrcoef(dm[x], dm.res)[0, 1]
        bh = np.polyfit(df[x], df.res, 1)
        print(f"live day-mean res ~ {x}: slope {b[0]:.4f} r {r:.2f} | hourly slope {bh[0]:.4f}; mean {x} {df[x].mean():.1f}")
    dmd = dm.asfreq("D")
    print("live day mean res vs D-1 res:", lagcorr(dmd.res, dmd.res.shift(1)))
    # predictability at gate: D mean spread ~ D-1 00-11 spread, history vs live slope
    for k, d0 in S.items():
        d = daily(d0); m = d.m.notna() & d.am.shift(1).notna()
        b = np.polyfit(d.am.shift(1)[m], d.m[m], 1)
        print(f"{k}: D mean ~ D-1 am  slope {b[0]:.3f} icpt {b[1]:.2f}")
    print("\nlive daily table\n", dm.round(1).to_string())


if __name__ == "__main__":
    main()
