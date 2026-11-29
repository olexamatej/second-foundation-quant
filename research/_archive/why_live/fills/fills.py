"""Read-only fill/execution analysis of runs/live/pnl.jsonl (+ v2rd_dhat.jsonl D̂). Writes fills_hourly.csv."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

R = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
K = 0.0195

def version(ts):
    t = ts[11:19]
    if t < "20:20:30": return "v2"
    if t < "20:30:30": return "v2r"
    if t < "20:35:00": return "v2rd"
    return "v2rb"

rows = []
for line in open(R / "runs/live/pnl.jsonl"):
    r = json.loads(line)
    if r["strategy"] == "v0": continue
    for h in r["hours"]:
        rows.append(dict(day=r["day"], ver=version(r["submitted_utc"]), **h))
df = pd.DataFrame(rows)
df["delivery_utc"] = pd.to_datetime(df["day"] + " " + df["hour"] + ":00", utc=True)
dh = {}
for line in open(R / "runs/live/v2rd_dhat.jsonl"):
    try:
        x = json.loads(line); dh[pd.Timestamp(x["delivery_utc"])] = (x["d_hat"], x.get("source", "live"))
    except Exception: pass
df["d_hat"] = df["delivery_utc"].map(lambda t: dh.get(t, (np.nan,))[0])
df["dsrc"] = df["delivery_utc"].map(lambda t: dh.get(t, (None, None))[1])
df["sgn"] = np.where(df.side == "buy", 1.0, -1.0)
df["isfill"] = df.filled > 0
df["slack"] = df.sgn * (df.price - df.da)            # >=0 filled; <0 => missed by -slack EUR
df["spread"] = df.realised - df.da
df["pot"] = df.mw * df.sgn * df.spread               # PnL had it filled (ignores own impact)
df["surprise"] = df.da - df.d_hat                    # DA − D̂
df["lim_off"] = df.sgn * (df.price - df.d_hat)       # limit vs D̂ in our favour direction
df.to_csv(OUT / "fills_hourly.csv", index=False)
pd.set_option("display.width", 200)

print("== (1) fill rate by version × side")
g = df.groupby(["ver", "side"])
print(pd.DataFrame(dict(n=g.size(), fill=g.isfill.mean().round(2), pnl=g.pnl.sum().round(0),
      pot_unfilled=g.apply(lambda x: x.pot[~x.isfill].sum()).round(0),
      pot_unf_pos_share=g.apply(lambda x: (x.pot[~x.isfill] > 0).mean()).round(2),
      med_gap_unf=g.apply(lambda x: (-x.slack[~x.isfill]).median()).round(1),
      med_slack_fill=g.apply(lambda x: x.slack[x.isfill].median()).round(1),
      hit_fill=g.apply(lambda x: (x.pnl[x.isfill] > 0).mean()).round(2))))
print("days per version", df.groupby("ver").day.nunique().to_dict())

print("\n== unfilled: gap to DA buckets (EUR/MWh) and potential PnL")
u = df[~df.isfill].copy()
u["gapb"] = pd.cut(-u.slack, [0, 2, 5, 10, 20, 40, 1e9])
print(u.groupby(["side", "gapb"], observed=True).agg(n=("pot", "size"), pot=("pot", "sum"), hit=("pot", lambda x: (x > 0).mean())).round(1))

print("\n== filled: slack buckets and realised PnL")
f = df[df.isfill].copy()
f["slb"] = pd.cut(f.slack, [-1e-9, 2, 5, 10, 20, 40, 1e9])
print(f.groupby(["side", "slb"], observed=True).agg(n=("pnl", "size"), pnl=("pnl", "sum"), hit=("pnl", lambda x: (x > 0).mean())).round(1))

print("\n== counterfactual: shift every limit by δ toward DA-favourable (δ>0 = less aggressive = needs better DA)")
for ver in [None, "v2", "v2rd+v2rb"]:
    d = df if ver is None else (df[df.ver == "v2"] if ver == "v2" else df[df.ver.isin(["v2rd", "v2rb"])])
    res = {}
    for delta in [-40, -20, -10, -5, 0, 5, 10, 20]:
        fil = d.slack - delta >= 0
        res[delta] = round(float((d.pot * fil).sum()))
    print(ver or "all", res)
    for s in ["buy", "sell"]:
        ds = d[d.side == s]
        print("   ", s, {delta: round(float((ds.pot * (ds.slack - delta >= 0)).sum())) for delta in [-40, -20, -10, -5, 0, 5, 10, 20]},
              "always-fill", round(float(ds.pot.sum())))

print("\n== (2) adverse selection by sign(DA − D̂) (rows with D̂)")
a = df.dropna(subset=["d_hat"]).copy()
a["sur_sgn"] = np.where(a.surprise > 0, "DA>D̂", "DA<D̂")
print(a.groupby(["side", "sur_sgn", "isfill"]).agg(n=("pot", "size"), pnl_or_pot=("pot", "sum"), mean_spread=("spread", "mean"),
      hit=("pot", lambda x: (x > 0).mean())).round(1))
print("dsrc counts", a.dsrc.value_counts(dropna=False).to_dict(), "missing d_hat", int(df.d_hat.isna().sum()))
# β: does spread fall with DA surprise?
X = np.c_[np.ones(len(a)), a.surprise]
b = np.linalg.lstsq(X, a.spread, rcond=None)[0]
print("spread = %.2f + %.3f·(DA−D̂)  corr=%.2f  n=%d" % (b[0], b[1], np.corrcoef(a.surprise, a.spread)[0, 1], len(a)))
print("mean DA−D̂ by version", a.groupby("ver").surprise.mean().round(1).to_dict())
# fill-conditional mean spread × sgn
a["edge"] = a.sgn * a.spread
print("sgn·spread mean: filled %.2f unfilled %.2f" % (a.edge[a.isfill].mean(), a.edge[~a.isfill].mean()))

print("\n== (3) v2rd/v2rb detail")
v = df[df.ver.isin(["v2rd", "v2rb"])]
print(v.groupby(["day", "ver", "side"]).agg(n=("pnl", "size"), fill=("isfill", "mean"), pnl=("pnl", "sum"), pot=("pot", "sum"),
      gap_med=("slack", "median")).round(1))
print("buy fill rate v2 %.2f vs v2rd+ %.2f; sell %.2f vs %.2f" % (
    df[(df.ver == "v2") & (df.side == "buy")].isfill.mean(), v[v.side == "buy"].isfill.mean(),
    df[(df.ver == "v2") & (df.side == "sell")].isfill.mean(), v[v.side == "sell"].isfill.mean()))
