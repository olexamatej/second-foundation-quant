"""Summarise ON−OFF from out/hours_*.parquet -> summary.md.  .venv/bin/python research/solar180/summarize.py"""
from pathlib import Path
import numpy as np, pandas as pd

OUT = Path(__file__).parent / "out"
lines = ["# Solar geometry ON vs OFF (history walk-forward, 10 orders/side)", ""]
for sz, name in (("agg20_0.5", "v2rs"), ("top0", "v2rb")):
    for L in (180, 60):
        f_on, f_off = OUT / f"hours_{sz}_on_{L}.parquet", OUT / f"hours_{sz}_off_{L}.parquet"
        if not (f_on.exists() and f_off.exists()):
            continue
        on, off = pd.read_parquet(f_on), pd.read_parquet(f_off)
        h = on.merge(off, on=["day", "hour"], suffixes=("_on", "_off"))
        h["d"] = h["pnl_on"] - h["pnl_off"]
        dd = h.groupby("day")[["pnl_on", "pnl_off", "d"]].sum().sort_index()
        def t(x): return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 1 and x.std() > 0 else np.nan
        last = lambda k: dd.tail(k)
        lines += [f"## {name} @ {L} MW ({len(dd)} days {dd.index[0]}..{dd.index[-1]})", "",
                  "| window | ON | OFF | ON−OFF | €/day | t | better days |", "|---|---|---|---|---|---|---|"]
        for lab, x in (("all", dd), ("90 d", last(90)), ("30 d", last(30))):
            lines.append(f"| {lab} | {x.pnl_on.sum():,.0f} | {x.pnl_off.sum():,.0f} | {x.d.sum():,.0f} | {x.d.mean():,.0f} | "
                         f"{t(x.d):.2f} | {(x.d > 0).mean():.0%} |")
        top5 = dd.d.abs().nlargest(5).index
        lines += ["", f"- worst day ON−OFF: {dd.d.idxmin()} {dd.d.min():,.0f}; best {dd.d.idxmax()} {dd.d.max():,.0f}; "
                  f"without top-5 |Δ| days: {dd.d.drop(top5).sum():,.0f} (t {t(dd.d.drop(top5)):.2f})",
                  f"- worst day ON: {dd.pnl_on.idxmin()} {dd.pnl_on.min():,.0f} vs OFF same day {dd.loc[dd.pnl_on.idxmin(), 'pnl_off']:,.0f}"]
        h["win"] = np.where(h["hour"].between(9, 15), "09-15", "other")
        hw = h.groupby(["day", "win"])["d"].sum().unstack(fill_value=0)
        lines.append("- by hours: " + "; ".join(f"{c} {hw[c].sum():,.0f} (t {t(hw[c]):.2f})" for c in hw.columns))
        sw = h.groupby(["hour"]).apply(lambda g: (np.sign(g.net_on) != np.sign(g.net_off)).mean())
        lines.append(f"- side flips (net sign differs) 09-15 UTC: {sw.loc[9:15].mean():.0%} of hours, other {sw.drop(range(9, 16)).mean():.0%}")
        m = dd.copy(); m["month"] = pd.to_datetime(m.index).strftime("%Y-%m")
        mm = m.groupby("month")["d"].agg(["sum", "count"])
        lines += ["", "| month | ON−OFF | days |", "|---|---|---|"] + [f"| {k} | {r['sum']:,.0f} | {r['count']:.0f} |" for k, r in mm.iterrows()]
        lines.append("")
(Path(__file__).parent / "summary.md").write_text("\n".join(lines))
print("\n".join(lines))
