"""Paired daily stats: arm − base on live re-clear (kr 0 and kr 0.0195), live proxy, history engine. -> out/stats.md"""
from pathlib import Path
import numpy as np, pandas as pd
O = Path(__file__).resolve().parent / "out"
R = pd.read_csv(O / "live_reclear.csv"); P = pd.read_csv(O / "live_proxy.csv")
Hd = pd.read_parquet(O / "hist_daily.parquet") if (O / "hist_daily.parquet").exists() else None
ARMS = ["off", "off_ondrift", "wa0.5", "wa1.0", "wa1.5", "off+wa0.5", "off+wa1.0", "off+wa1.5", "ws", "off+ws"]


def st(x):
    x = x.dropna(); n = len(x)
    t = x.mean() / (x.std() / np.sqrt(n)) if n > 2 and x.std() > 0 else np.nan
    return f"{x.sum()/1e3:+.1f}k t{t:+.2f}", t, x.sort_values().iloc[:-5].sum() / 1e3 if n > 5 else np.nan


def wins(idx):
    i = pd.to_datetime(pd.Series(idx))
    return {"all": np.ones(len(i), bool), "Aug-Oct(07-31..10-31)": ((i >= "2025-07-31") & (i < "2025-11-01")).to_numpy(),
            "nolag1 real 10-09..10-29": ((i >= "2025-10-09") & (i <= "2025-10-29")).to_numpy(),
            "Nov-01-25": ((i >= "2025-11-01") & (i < "2026-01-26")).to_numpy(), "post-H13 01-26+": (i >= "2026-01-26").to_numpy()}


out, tl = [], {}
for lab, df, sfx in (("RECLEAR kr0", R, ""), ("RECLEAR kr0.0195", R, "|kr")):
    g = df.groupby("day")[[c + sfx for c in ["base"] + ARMS]].sum(); g.columns = ["base"] + ARMS
    W = wins(g.index); rows = []
    for a in ARMS:
        dlt = g[a] - g["base"]; r = {"arm": a}
        for w, m in W.items(): r[w] = st(dlt[m])[0]
        r["ex5 all"] = f"{st(dlt)[2]:+.1f}k"; rows.append(r); tl[(lab, a)] = st(dlt)[1]
    out.append(f"## {lab} (60 MW, {len(g)} d, base {g.base.sum()/1e3:.0f}k)\n" + pd.DataFrame(rows).set_index("arm").to_string())
gp = P.groupby("day")[["base"] + ARMS].sum(); i = pd.to_datetime(pd.Series(gp.index))
PW = {"all": np.ones(len(i), bool), "20MW 01-01..07-30": (i < "2025-07-31").to_numpy(), **{k: v for k, v in wins(gp.index).items() if k != "all"}}
rows = []
for a in ARMS:
    dlt = gp[a] - gp["base"]; r = {"arm": a}
    for w, m in PW.items(): r[w] = st(dlt[m])[0]
    r["ex5 all"] = f"{st(dlt)[2]:+.1f}k"; rows.append(r)
out.append(f"## PROXY (q=clip(Ŝ/2K0,±60)·spread, {len(gp)} d)\n" + pd.DataFrame(rows).set_index("arm").to_string())
if Hd is not None:
    rows = []; i = Hd.index
    HW = {"550 d": np.ones(len(i), bool), "half1 (to 2024-03)": (i < Hd.index[len(i)//2]), "half2": (i >= Hd.index[len(i)//2])}
    for a in [c for c in Hd.columns if c not in ("rec", "on")]:
        b = "on"; dlt = Hd[a] - Hd[b]; r = {"arm": a + " − on"}
        for w, m in HW.items(): r[w] = st(dlt[m])[0]
        r["ex5"] = f"{st(dlt)[2]:+.1f}k"; rows.append(r); tl[("hist", a)] = st(dlt)[1]
    for a in ("off+wa0.5", "off+wa1.0", "off+wa1.5"):
        dlt = Hd[a] - Hd["off"]; r = {"arm": a + " − off"}
        for w, m in HW.items(): r[w] = st(dlt[m])[0]
        r["ex5"] = f"{st(dlt)[2]:+.1f}k"; rows.append(r)
    out.append(f"## HISTORY engine 550 d (H13 ladder, rec base {Hd.rec.sum()/1e6:.3f}M, on {Hd.on.sum()/1e6:.3f}M)\n" + pd.DataFrame(rows).set_index("arm").to_string())
    rows = []
    for a in ["off", "wa0.5", "wa1.0", "wa1.5", "off+wa0.5", "off+wa1.0", "off+wa1.5"]:
        th = tl.get(("hist", a.replace("wa", "on+wa") if a.startswith("wa") else a)); tv = tl[("RECLEAR kr0", a)]
        rows.append({"arm": a, "t_hist": round(th, 2), "t_live reclear": round(tv, 2), "z": round((th + tv) / np.sqrt(2), 2)})
    out.append("## z\n" + pd.DataFrame(rows).set_index("arm").to_string())
(O / "stats.md").write_text("\n\n".join(out)); print("\n\n".join(out))
