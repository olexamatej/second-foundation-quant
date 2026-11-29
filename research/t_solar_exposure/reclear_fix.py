"""Task 3: exact re-clear of the pre-registered fixes on released curves (2026-05-06..2027-12-19), k 0.02/0.028."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
sys.path.insert(0, str(Path(__file__).parent)); from fixes import dq, d  # same frame, same pre-registered dq
d = d.assign(dA=dq("A"), dB=dq("B"), dC=dq("C")).set_index(["day", "h"])
books, nets = rc.own_books(); cf = rc.curves()
def mkt(q): return [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
rows = []
for day, f in sorted(cf.items()):
    if day < "2026-05-06" or day not in books: continue
    for pr in json.loads(Path(f).read_text())["products"]:
        h = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC").hour
        if not 8 <= h <= 15 or (day, h) not in d.index: continue
        r = d.loc[(day, h)]
        if not (r.dA or r.dB or r.dC): continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        Sb, Db = rc.strip(pp, S, D, books[day].get(h, []))
        q0 = nets[day].get(h, 0.0); cap = r.cap
        rec = dict(day=day, h=h, rt=r.rt, q_own=q0)
        for n, x in [("BASE", 0.0), ("A", r.dA), ("B", r.dB), ("C", r.dC)]:
            rec[n + "|q"], rec[n + "|cp"] = rc.reclear(pp, Sb, Db, mkt(float(np.clip(q0 + x, -cap, cap))))
        rows.append(rec)
R = pd.DataFrame(rows); R.to_parquet("/tmp/sfk_solar_reclear.parquet")
alld = sorted(d.index.get_level_values(0).unique()); alld = [x for x in alld if "2026-05-06" <= x <= "2027-12-19" and x in books]
def daily(n, k):
    v = (R[n + "|q"] * (R.rt - k * (R[n + "|q"] - R.q_own) - R[n + "|cp"])).groupby(R.day).sum()
    return v.reindex(alld).fillna(0.0)
base_tot = d.reset_index().groupby("day").pnl.sum().reindex(alld)
for k in (0.02, 0.028):
    print(f"\n===== curve re-clear k={k}, Δ vs BASE (live net re-cleared), days {len(alld)}")
    b = daily("BASE", k)
    for n in "ABC":
        x = daily(n, k) - b
        for lab, a, e in [("60MW 26-05..11", "2026-05-06", "2026-11-23"), ("180MW 26-11..27-12", "2026-11-23", "9999"),
                          ("180 sunny 27-04..09", "2027-04-01", "2027-10-01"), ("Feb-Apr 2027", "2027-02-01", "2027-05-01")]:
            m = (x.index >= a) & (x.index < e); xb = base_tot[m]; nb = xb + x[m]
            print(f" {n} {lab:20s} Δ {rc.stats(x[m])} | sd {xb.std()/1e3:5.1f}->{nb.std()/1e3:5.1f}k worst {xb.min()/1e3:6.1f}->{nb.min()/1e3:6.1f}k")
