"""Task 1b: which GATE-KNOWN wind features flag the loss? Uses ALL days (no realised label as filter).
Gate features: data/sf_shadow/feats.parquet (rebuilt gate briefs, 2025-09-01..2026-07-16): wind consensus, wind_disp,
wind_rev (D-1 rev), plus derived ramp (h - h-1) and day-mean wind vs trailing 28-day mean of day means (D-2 back)."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
H = pd.read_parquet("/tmp/sf_wind_gap_H.parquet"); D = pd.read_parquet("/tmp/sf_wind_gap_D.parquet")
F = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
F["day"] = F.index.strftime("%Y-%m-%d")
F["ramp"] = F.groupby("day").wind.diff().fillna(0)
dm = F.groupby("day").wind.mean()
F["wday"] = F.day.map(dm)
trail = dm.shift(2).rolling(28, min_periods=10).mean()  # days <= D-2 are settled at the gate
F["wanom"] = F.day.map(dm - trail)
X = H.set_index("t").join(F[["wind", "wind_disp", "wind_rev", "ramp", "wday", "wanom", "on", "netload"]], how="inner")
X = X[X.shat.notna()]
X["r"] = X.spread - X.shat
print("hours", len(X), "days", X.day.nunique(), X.day.min(), X.day.max())
feats = ["wind", "wday", "wanom", "wind_disp", "wind_rev", "ramp"]


def ctc(y, x, g):
    """day-clustered t of slope y~x (+const)."""
    m = np.isfinite(y) & np.isfinite(x); y, x, g = y[m], x[m], g[m]
    x = (x - x.mean()) / x.std(); A = np.c_[np.ones_like(x), x]
    b = np.linalg.lstsq(A, y, rcond=None)[0]; e = y - A @ b
    XtXi = np.linalg.inv(A.T @ A); meat = np.zeros((2, 2))
    for k in np.unique(g):
        s = A[g == k].T @ e[g == k]; meat += np.outer(s, s)
    V = XtXi @ meat @ XtXi
    return b[1], b[1] / np.sqrt(V[1, 1])


def partial(y, x, c, g):
    m = np.isfinite(y) & np.isfinite(x) & np.isfinite(c)
    y, x, c, g = y[m], x[m], c[m], g[m]
    A = np.c_[np.ones_like(c), c]
    rx = x - A @ np.linalg.lstsq(A, x, rcond=None)[0]; ry = y - A @ np.linalg.lstsq(A, y, rcond=None)[0]
    return ctc(ry, rx, g)


g = X.day.to_numpy()
print("\nper-sd slope (€/MWh) and day-clustered t, all hours:")
print(f"{'feature':10s} {'spread':>14s} {'r=spread-Ŝ':>14s} {'r|Ŝ':>14s} {'c_wind':>14s} {'u=sgnŜ·spr':>14s}")
for f in feats:
    x = X[f].to_numpy(float)
    cols = [ctc(X.spread.to_numpy(), x, g), ctc(X.r.to_numpy(), x, g), partial(X.r.to_numpy(), x, X.shat.to_numpy(), g),
            ctc(X.c_wind.to_numpy(), x, g), ctc((np.sign(X.shat) * X.spread).to_numpy(), x, g)]
    print(f"{f:10s} " + " ".join(f"{b:+6.2f}({t:+5.2f})" for b, t in cols))
print("\nbinned by gate wind level quintile (all hours): mean spread, mean Ŝ, r, hit, our pnl/h")
X["hit"] = np.sign(X.net) == np.sign(X.spread)
X["wq"] = pd.qcut(X.wind, 5, labels=False)
print(X.groupby("wq").agg(wind=("wind", "mean"), spread=("spread", "mean"), shat=("shat", "mean"), r=("r", "mean"),
      cw=("c_wind", "mean"), hit=("hit", "mean"), pnl=("pnl", "mean"), net=("net", "mean")).round(2))
X["dq"] = pd.qcut(X.wind_disp, 5, labels=False)
print(X.groupby("dq").agg(disp=("wind_disp", "mean"), spread=("spread", "mean"), shat=("shat", "mean"), r=("r", "mean"),
      cw_abs=("c_wind", lambda s: s.abs().mean()), hit=("hit", "mean"), pnl=("pnl", "mean")).round(2))
X["rq"] = pd.qcut(X.wind_rev, 5, labels=False, duplicates="drop")
print(X.groupby("rq").agg(rev=("wind_rev", "mean"), spread=("spread", "mean"), shat=("shat", "mean"), r=("r", "mean"),
      cw=("c_wind", "mean"), hit=("hit", "mean"), pnl=("pnl", "mean")).round(2))
# day level: gap vs gate day features (ALL days)
Dd = D.set_index("day").join(F.groupby("day")[["wday", "wanom", "wind_disp", "wind_rev"]].mean(), how="inner")
Dd["shat_day"] = X.groupby("day").shat.mean()
print("\nDAY level (all days, n=%d): corr with gap(us-median), full_buy, our day pnl" % len(Dd))
for f in ["wday", "wanom", "wind_disp", "wind_rev", "shat_day"]:
    print(f, *(round(Dd[[f, c]].corr().iloc[0, 1], 3) for c in ["gap", "full_buy", "us"]))
Dd["wdq"] = pd.qcut(Dd.wday, 4, labels=False)
print(Dd.groupby("wdq").agg(n=("gap", "size"), wday=("wday", "mean"), gap=("gap", "sum"), fb=("full_buy", "mean"),
      shat=("shat_day", "mean"), us=("us", "mean"), med=("med", "mean")).round(1))
print("\nlast-block (2026-06-01..) same day quartiles:")
L = Dd[Dd.index >= "2026-06-01"]
print(L.groupby("wdq").agg(n=("gap", "size"), gap=("gap", "sum"), fb=("full_buy", "mean"), shat=("shat_day", "mean")).round(1))
X.to_parquet("/tmp/sf_wind_gap_X.parquet")
