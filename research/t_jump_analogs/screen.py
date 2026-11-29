"""Quick screen: midnight-jump analogs. Day signal x_D (gate-known: D 00:00 forecast vs D-1 23:00 forecast).
For each signal: corr with the quantity's own error (realised - da_view) by hour block (persistence), corr with spread y,
and gross unit PnL  sum_h x*w*y  per hour block (t over days), R2 and R3 separately, plus partial vs live wind z."""
import numpy as np, pandas as pd

P = pd.read_parquet("/tmp/tja/panel.parquet")
P["net"] = P.net.fillna(0.0)
P["era"] = np.where(P.day >= "2026-11-23", "R3", "R2")
days = sorted(P.day.unique())
H0 = P[P.h == 0].set_index("day"); H23 = P[P.h == 23].set_index("day")
prev = pd.Series(days[:-1], index=days[1:])  # D -> D-1


def jump(col):
    a = H0[col].reindex(prev.index); b = H23[col].reindex(prev.values).values
    return pd.Series(a.values - b, index=prev.index)


S = {}
wp = [jump(f"wind{i}") for i in range(4)]
S["wz_live"] = (sum(wp) / 4 - 300) / 2300
for i in range(4):
    S[f"wj{i}"] = wp[i] / 2300
S["wj_da"] = jump("wind_da") / 2300
lp = [jump(f"load{i}") for i in range(4)]
S["lj_mean"] = sum(lp) / 4 / 1200
for i in range(4):
    S[f"lj{i}"] = lp[i] / 1200
S["lj_da"] = jump("load_da") / 1200
S["thj_ann"] = jump("th_ann") / 1000
# thermal availability is ex post (error = available - announced); D-1 23h available is NOT gate-known -> skip
# solar: no midnight anchor. Proxy anchor = D-1 sunrise profile: mean over h 5..9 of (sol(D,h) - sol(D-1,h)) per provider mean
sm = P.assign(sm=P[[f"solar{i}" for i in range(4)]].mean(1)).pivot(index="day", columns="h", values="sm")
S["sj_sunrise"] = ((sm[list(range(5, 10))] - sm[list(range(5, 10))].shift(1)).mean(1) / 500)
S = pd.DataFrame(S)
S.to_parquet("/tmp/tja/signals.parquet")
print(S.describe().T[["count", "mean", "std"]].round(3).to_string())
print("\ncorr between signals (R3):"); print(S[S.index >= "2026-11-23"][["wz_live", "wj_da", "lj_mean", "lj1", "thj_ann", "sj_sunrise"]].corr().round(2).to_string())

P = P.join(S, on="day")
P["werr"] = P.wind_real - P.wind_da; P["lerr"] = P.load_real - P.load_da; P["therr"] = P.th_av - P.th_ann
P["serr"] = P.solar_real - P.solar_da
P["blk"] = pd.cut(P.h, [-1, 5, 11, 17, 23], labels=["00-05", "06-11", "12-17", "18-23"])
ERR = {"w": "werr", "l": "lerr", "t": "therr", "s": "serr"}


def tstat(v):
    v = v.dropna(); return v.mean() / (v.std() / np.sqrt(len(v))) if len(v) > 5 else np.nan


print("\n=== per signal: corr(x, own err) | corr(x, y) | gross unit PnL EUR/day per MW/z (t) by block; R2 then R3")
for s in S.columns:
    e = ERR[s[0]]
    print(f"\n{s}")
    for era in ("R2", "R3"):
        x = P[P.era == era]
        row = f"  {era}"
        for b in ["00-05", "06-11", "12-17", "18-23"]:
            xb = x[x.blk == b]
            ce = xb[[s, e]].corr().iloc[0, 1]; cy = xb[[s, "y"]].corr().iloc[0, 1]
            g = (xb[s] * xb.y).groupby(xb.day).sum()
            row += f" | {b} ce{ce:+.2f} cy{cy:+.2f} g{g.mean():+6.0f}(t{tstat(g):+4.1f})"
        print(row)

print("\n=== partial: residualise signal on wz_live (per era), gross unit PnL of residual by block")
for s in [c for c in S.columns if c != "wz_live"]:
    row = f"{s:11s}"
    for era in ("R2", "R3"):
        Sd = S[(S.index >= "2026-11-23") == (era == "R3")].dropna()
        b = np.polyfit(Sd.wz_live, Sd[s], 1)[0]
        r = (Sd[s] - b * Sd.wz_live)
        x = P[P.era == era].copy(); x["r"] = x.day.map(r)
        for blk in ["00-05", "06-11", "12-17", "18-23"]:
            xb = x[x.blk == blk]; g = (xb.r * xb.y).groupby(xb.day).sum()
            row += f" {era}{blk[:2]} {g.mean():+5.0f}({tstat(g):+4.1f})"
    print(row)
