"""Summarise research/aggr/h1_hist/out -> summary.csv, selection.csv (printed as markdown)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent
OUT = D / "out"
rows = []
for f in sorted(OUT.glob("*_*.csv")):
    base, rest = ("no_dhat", f.stem[8:]) if f.stem.startswith("no_dhat_") else ("v2rb", f.stem[5:])
    v, L = rest.rsplit("_", 1)
    d = pd.read_csv(f)
    ref = OUT / f"{base}_agg20_0.5_{L}.csv"
    if not ref.exists():
        continue
    r = pd.read_csv(ref)
    pnl, cum = d["pnl"], d["pnl"].cumsum()
    diff = pnl.to_numpy() - r["pnl"].to_numpy()
    mam = pd.to_datetime(d["day"]).dt.month.isin([3, 4, 5]).to_numpy()
    dm = diff[mam]
    rows.append({"base": base, "mw": float(L), "variant": v, "total_k": pnl.sum() / 1e3, "90d_k": pnl.tail(90).sum() / 1e3,
                 "30d_k": pnl.tail(30).sum() / 1e3, "MAM_k": pnl[mam].sum() / 1e3,
                 "sharpe": pnl.mean() / pnl.std() * np.sqrt(365), "maxdd_k": (cum - cum.cummax()).min() / 1e3,
                 "vs_v2rs_k": diff.sum() / 1e3, "t_vs_v2rs": diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if diff.std() > 0 else 0.0,
                 "90d_vs_v2rs_k": diff[-90:].sum() / 1e3,
                 "t90_vs_v2rs": diff[-90:].mean() / (diff[-90:].std(ddof=1) / np.sqrt(90)) if diff[-90:].std() > 0 else 0.0,
                 "MAM_vs_v2rs_k": dm.sum() / 1e3, "tMAM": dm.mean() / (dm.std(ddof=1) / np.sqrt(len(dm))) if dm.std() > 0 else 0.0,
                 "mwh_k": d["filled_mwh"].sum() / 1e3})
s = pd.DataFrame(rows).sort_values(["base", "mw", "variant"]).round(2)
s.to_csv(D / "summary.csv", index=False)
print(s.to_string(index=False))

sel = []
for f in sorted(OUT.glob("orders_*.parquet")):
    o = pd.read_parquet(f)
    o["un"] = o["vol"] - o["fill"]
    o["e_un"] = o["un"] * o["edge"]
    o["e_f"] = o["fill"] * o["edge"]
    for name, g in [("all", o), ("16-19 UTC", o[o["hour"].between(16, 19)]), ("other", o[~o["hour"].between(16, 19)])]:
        un = g[g["un"] > 1e-9]
        sel.append({"set": f.stem[7:], "hours": name, "fill_rate": g["fill"].sum() / g["vol"].sum(),
                    "filled_edge_mw": g["e_f"].sum() / g["fill"].sum(), "unfilled_edge_mw": g["e_un"].sum() / g["un"].sum(),
                    "unf_correct_k": un.loc[un["edge"] > 0, "e_un"].sum() / 1e3,
                    "unf_wrong_k": -un.loc[un["edge"] < 0, "e_un"].sum() / 1e3,
                    # slope of edge on how far the limit missed DA (unfilled MW only; >0 miss = more passive)
                    "slope_edge_on_miss": np.polyfit(-un["lim_minus_da"], un["edge"], 1, w=un["un"])[0] if len(un) > 2 else np.nan})
sl = pd.DataFrame(sel).round(3)
sl.to_csv(D / "selection.csv", index=False)
print(sl.to_string(index=False))
