import numpy as np, pandas as pd
R = pd.read_parquet("hourly.parquet"); Lh = pd.read_parquet("live_hours.parquet")
R["filled"] = R.net.abs() > 0; R["traded"] = R.q > 0
D = R.groupby(["base", "variant", "limit", "day", "period"]).agg(pnl=("pnl", "sum"), allfill=("allfill", "sum"),
      fills=("filled", "sum"), orders=("traded", "sum"), fillmw=("net", lambda x: x.abs().sum()), qmw=("q", "sum")).reset_index()
ref = D[(D.base == "v2rb") & (D.variant == "agg20_0.5")].set_index(["limit", "day"])["pnl"]
out = []
for (b, v, L), x in D.groupby(["base", "variant", "limit"]):
    x = x.set_index(["limit", "day"]); dd = x.pnl - ref.reindex(x.index)
    t = dd.mean() / dd.std() * np.sqrt(len(dd)) if dd.std() > 0 else 0.0
    jf, ma = x.period == "janfeb", x.period == "mar_apr"
    out.append(dict(base=b, variant=v, limit=L, days=len(x), total=x.pnl.sum(), janfeb=x.pnl[jf].sum(), mar=x.pnl[ma].sum(),
                    d_vs_v2rs=dd.sum(), t=t, d_janfeb=dd[jf].sum(), d_mar=dd[ma].sum(), t_mar=(dd[ma].mean()/dd[ma].std()*np.sqrt(ma.sum())) if dd[ma].std()>0 else 0,
                    worst_day=x.pnl.min(), worst_d=dd.min(), better_days=int((dd > 0).sum()), fill_rate=x.fills.sum()/max(1,x.orders.sum()),
                    mw_fill=x.fillmw.sum()/max(1e-9,x.qmw.sum()), allfill=x.allfill.sum()))
S = pd.DataFrame(out); S.to_csv("summary.csv", index=False, float_format="%.2f")
pd.set_option("display.width", 250)
for L in (20.0, 60.0, 180.0):
    print(f"\n=== {L:g} MW (k EUR; Δ vs v2rb-base agg20_0.5 = v2rs) ===")
    s = S[S.limit == L].copy()
    for c in ["total", "janfeb", "mar", "d_vs_v2rs", "d_janfeb", "d_mar", "worst_day", "worst_d", "allfill"]:
        s[c] = (s[c] / 1000).round(1)
    print(s.drop(columns=["limit"]).round(2).to_string(index=False))
# sanity at 20 MW: live vs replay base
ld = Lh.groupby("day")[["live_pnl", "live_allfill"]].sum()
for b in ("v2rb", "no_dhat"):
    x = D[(D.base == b) & (D.limit == 20) & (D.variant.isin(["base", "agg20_0.5", "agg100_1"]))].pivot(index="day", columns="variant", values="pnl")
    j = ld.join(x)
    print(f"\nsanity 20MW {b}: corr(live,base)={j.live_pnl.corr(j['base']):.2f}")
    print((j.groupby(j.index < "2025-03-01").sum() / 1000).round(1))
