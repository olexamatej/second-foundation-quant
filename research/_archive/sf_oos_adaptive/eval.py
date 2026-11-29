"""Paired daily stats of each arm vs active from /tmp/sfoos/orders_*.parquet."""
import numpy as np, pandas as pd
ARMS = ["v2a_pure_fast", "v2a_fast", "v2a_resid", "v2a_nowind"]
H = {a: pd.read_parquet(f"/tmp/sfoos/orders_{a}.parquet").set_index("t") for a in ["active"] + ARMS}
WIN = {"Aug-Sep (in-sample, 07-31..09-28)": ("2025-07-31", "2025-09-28"), "Oct+ OOS (10-01..11-21)": ("2025-10-01", "2025-11-21")}
def hit(h):
    m = h.q != 0
    return (np.sign(h.q[m]) == np.sign(h.spread[m])).mean()
for wn, (a, b) in WIN.items():
    print(f"\n## {wn}")
    sl = {k: v[(v.index >= pd.Timestamp(a, tz="UTC")) & (v.index < pd.Timestamp(b, tz="UTC") + pd.Timedelta(days=1))] for k, v in H.items()}
    act = sl["active"]; ad = act.pnl.groupby(act.index.floor("D")).sum()
    print(f"days {len(ad)}  active total {ad.sum()/1e3:+.0f}k  hit {hit(act):.3f}")
    print("| arm | arm k€ | Δ k€ | paired t | ex-top5 Δ k€ | wkday Δ (t) | wkend Δ (t) | hit arm/active | PASS |")
    print("|---|---|---|---|---|---|---|---|---|")
    for k in ARMS:
        h = sl[k]; d = h.pnl.groupby(h.index.floor("D")).sum().reindex(ad.index).fillna(0) - ad
        t = d.mean() / d.std(ddof=1) * np.sqrt(len(d))
        ex = d.drop(d.nlargest(5).index).sum()
        we = d.index.day_of_week >= 5
        def st(x): return f"{x.sum()/1e3:+.0f} ({x.mean()/x.std(ddof=1)*np.sqrt(len(x)):+.2f})"
        armtot = h.pnl.sum()
        ok = "PASS" if (t >= 2 and ex > 0) else "fail"
        print(f"| {k} | {armtot/1e3:+.0f} | {d.sum()/1e3:+.0f} | {t:+.2f} | {ex/1e3:+.0f} | {st(d[~we])} | {st(d[we])} | {hit(h):.3f}/{hit(act):.3f} | {ok} |")
    print("monthly Δ k€:", {k: (sl[k].pnl.groupby(sl[k].index.strftime('%Y-%m')).sum() - act.pnl.groupby(act.index.strftime('%Y-%m')).sum()).div(1e3).round(0).to_dict() for k in ARMS})
