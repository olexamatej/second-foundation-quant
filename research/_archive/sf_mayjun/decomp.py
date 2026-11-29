"""Task 1: where the May–June 2026 gap comes from. Read-only (runs/live/pnl.jsonl, data/krejzac, v2rb_shat). No API.

  .venv/bin/python research/sf_mayjun/decomp.py > research/sf_mayjun/out_decomp.txt
"""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
K = ROOT / "data/krejzac"
TOP = ['Els Quantre Fantàstics', 'fritezovane opice', 'aLLMighty aLLMonds', 'Gaians', '2Good2BeTrue']
WIN = {"CTRL 03-05..05-03": ("2026-03-05", "2026-05-03"), "MJ 05-04..06-07": ("2026-05-04", "2026-06-07"),
       "JUL 06-21..07-20 (hold-out)": ("2026-06-21", "2026-07-20"),
       "S25 05-04..06-30 (20MW)": ("2025-05-04", "2025-06-30"), "S25b 03-05..05-03 (20MW)": ("2025-03-05", "2025-05-03")}


def t(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


# ---- team daily pnl (exact, krejzac) ----
rows, hrs = [], []
for f in sorted((K / "days").glob("*.json")):
    d = json.loads(f.read_text())
    if not d.get("complete"):
        continue
    for tm in d["teams"]:
        rows.append(dict(day=d["day"], team=tm["team_name"], pnl=tm["pnl_eur"]))
    for h in d["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        hrs.append(dict(day=d["day"], hour=h["hour_utc"], spread=h["spread_eur_mwh"], our=h.get("our_pnl_eur") or 0.0,
                        net=h.get("our_net_mwh") or 0.0, drv=h.get("dominant_driver"), solar=c.get("solar"),
                        wind=c.get("wind"), load=c.get("load"), resid=c.get("residual"), cap=d["cap_mw"]))
T = pd.DataFrame(rows).pivot(index="day", columns="team", values="pnl"); T.index = pd.to_datetime(T.index)
H = pd.DataFrame(hrs); H["day"] = pd.to_datetime(H.day)
US = "bahnaci.cz"
med = T.median(axis=1)
print("=== A. team PnL per window, kEUR/day (exact daily, krejzac)")
for lab, (a, b) in WIN.items():
    x = T.loc[a:b]
    s = {n: x[n].mean() / 1e3 for n in [US] + TOP}
    print(f"{lab:26s} n={len(x):3d} us {s[US]:5.1f} med {med.loc[a:b].mean()/1e3:5.1f} | " +
          " ".join(f"{n[:6]} {s[n]:5.1f}" for n in TOP) + f" | top5 mean {np.mean([s[n] for n in TOP]):5.1f}")

# ---- our hourly pnl by hour of day (krejzac hours, our_pnl) ----
H["w"] = "rest"
for lab, (a, b) in WIN.items():
    H.loc[(H.day >= a) & (H.day <= b), "w"] = lab.split()[0]
nd = H.groupby("w").day.nunique()
print("\n=== B. our PnL by delivery hour, EUR/day")
P = H.groupby(["w", "hour"]).our.sum().unstack() .div(nd, axis=0)
print(P.loc[["CTRL", "MJ", "JUL", "S25b", "S25"]].round(0).to_string())
blk = {"00-05": range(0, 6), "06-08": range(6, 9), "09-15 solar": range(9, 16), "16-19": range(16, 20), "20-23": range(20, 24)}
print("\nblocks EUR/day (t over days):")
for w in ["CTRL", "MJ", "JUL", "S25b", "S25"]:
    x = H[H.w == w]
    out = []
    for k, r in blk.items():
        dd = x[x.hour.isin(r)].groupby("day").our.sum()
        out.append(f"{k} {dd.mean():7.0f} (t {t(dd):+.1f})")
    print(f"  {w:5s} " + " | ".join(out))

# ---- by side and by driver ----
print("\n=== C. our PnL by side (net>0 long / <0 short), EUR/day; and hit rate")
for w in ["CTRL", "MJ", "JUL", "S25b", "S25"]:
    x = H[H.w == w]; n = x.day.nunique()
    L, S = x[x.net > 0], x[x.net < 0]
    print(f"  {w:5s} long {L.our.sum()/n:7.0f} (hit {(L.spread>0).mean():.2f}, h/d {len(L)/n:4.1f}) | short {S.our.sum()/n:7.0f} "
          f"(hit {(S.spread<0).mean():.2f}, h/d {len(S)/n:4.1f}) | mean spread {x.spread.mean():+.1f}")
print("\n=== D. our PnL by dominant driver, EUR/day (share of hours)")
for w in ["CTRL", "MJ", "JUL", "S25b", "S25"]:
    x = H[H.w == w]; n = x.day.nunique()
    g = x.groupby("drv").our.sum() / n; sh = x.drv.value_counts(normalize=True)
    print(f"  {w:5s} " + " | ".join(f"{k} {g[k]:6.0f} ({sh[k]:.2f})" for k in g.index))

# ---- solar hours: our side vs the solar component ----
print("\n=== E. hours 09-15: mean spread, mean solar component, our net, pnl (EUR/day)")
for w in ["CTRL", "MJ", "JUL", "S25b", "S25"]:
    x = H[(H.w == w) & H.hour.between(9, 15)]; n = x.day.nunique()
    tr = x[x.net != 0]
    print(f"  {w:5s} spread {x.spread.mean():+6.1f} solar comp {x.solar.mean():+6.1f} | traded h/d {len(tr)/n:4.1f} long share "
          f"{(tr.net>0).mean():.2f} | pnl/d {x.our.sum()/n:7.0f} | sign(net)=sign(spread) {(np.sign(tr.net)==np.sign(tr.spread)).mean():.2f}")

# ---- big one-way days ----
print("\n=== F. one-way days (|mean spread| top tercile of the window) vs mixed, our and top5 EUR/day")
for w, (a, b) in [("CTRL", WIN["CTRL 03-05..05-03"]), ("MJ", WIN["MJ 05-04..06-07"]), ("JUL", WIN["JUL 06-21..07-20 (hold-out)"])]:
    x = H[(H.day >= a) & (H.day <= b)]
    ms = x.groupby("day").spread.mean()
    q = ms.abs().quantile(2 / 3)
    big = ms.index[ms.abs() >= q]
    tt = T.loc[a:b]
    for lab, idx in [("one-way", big), ("rest", ms.index.difference(big))]:
        print(f"  {w:5s} {lab:8s} n={len(idx):2d} us {tt.loc[idx, US].mean()/1e3:6.1f}k  top5 {tt.loc[idx, TOP].mean(axis=1).mean()/1e3:6.1f}k  med {med.loc[idx].mean()/1e3:5.1f}k")

# ---- gap us vs top5 per window, daily, t ----
print("\n=== G. daily gap top5-mean minus us (kEUR/day, t)")
for lab, (a, b) in WIN.items():
    g = T.loc[a:b, TOP].mean(axis=1) - T.loc[a:b, US]
    print(f"  {lab:26s} {g.mean()/1e3:5.1f}k  t {t(g):+.1f}")
