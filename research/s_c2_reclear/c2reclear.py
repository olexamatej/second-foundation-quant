"""PRE-REGISTERED (before results): C2_12 = clip(-12*b3*w_h, ±60); C2_8 = clip(-8*b3*w_h, ±60);
C2S8 = clip(C2_12 + S8, ±100) (S8 from t_summer_solar). b3 = mean 08-15 UTC solar err (realised - da_view, GW) over D-4..D-2 (calendar),
w_h = sd_h / max_{8..15} sd (sd_h >= 0.3 GW else 0). Legs at 180 MW; R2 60 MW days use leg/3. Market-order increment over logged live book,
exact curve re-clear (rhat_mm_verify harness), k 0.02 / 0.028."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT / "research/t_summer_solar"))
import reclear as M
rc = M.rc; OUT = Path(__file__).parent

def load(p):
    o = M.load(p); d = pd.read_csv(p, usecols=["forecasts.solar.realised_mw"]); o["sr"] = d["forecasts.solar.realised_mw"].values / 1e3; return o

def c2legs(d):
    m = d[d.h.between(8, 15)]
    dm = m.groupby("day").agg(se=("sr", "mean"), sdm=("dav", "mean"), sdx=("dav", "max"))
    dm["se"] = dm.se - dm.sdm
    dm = dm.reindex(pd.date_range(dm.index.min(), dm.index.max()).strftime("%Y-%m-%d"))
    dm["b3"] = dm.se.rolling(3).mean().shift(2)
    b3 = d.day.map(dm.b3).values; sdx = d.day.map(dm.sdx).values
    w = np.where(d.dav.values >= 0.3, d.dav.values / np.clip(sdx, 0.3, None), 0.0)
    base = np.nan_to_num(b3 * w)
    return {"C2_12": np.clip(-12 * base, -60, 60), "C2_8": np.clip(-8 * base, -60, 60)}, dm

def build():
    d = pd.concat([load("/tmp/sfk/full_r2.csv"), load("/tmp/sfk/full_r3.csv")], ignore_index=True).sort_values("t").drop_duplicates("t").reset_index(drop=True)
    L, _ = M.legs(d); C, dm = c2legs(d)
    d["S8"] = L["S8"]; d["C2_12"] = C["C2_12"]; d["C2_8"] = C["C2_8"]; d["C2S8"] = np.clip(C["C2_12"] + L["S8"], -100, 100)
    d["rt"] = d.da + d.s
    return d, dm

NAMES = ["C2_12", "C2_8", "C2S8"]
if __name__ == "__main__":
    d, dm = build(); d.to_parquet(OUT / "legs.parquet")
    F = d.set_index("t"); books, nets = rc.own_books(); cf = rc.curves()
    mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    rows = []
    for day, f in sorted(cf.items()):
        if day not in books or day < "2026-04-01": continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index: continue
            r = F.loc[t]
            if not np.isfinite(r.rt): continue
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
            Sb, Db = rc.strip(pp, S, D, live)
            rec = dict(day=day, h=t.hour, rt=r.rt, q_own=q_own, sc=sc, cap=cap, pp=pp, Sb=Sb, Db=Db)
            q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
            for k in NAMES:
                leg = float(np.clip(q_own + sc * r[k], -cap, cap) - q_own); rec[k + "|leg"] = leg
                rec[k + "|q"], rec[k + "|cp"] = (q, cp) if abs(leg) < 0.1 else rc.reclear(pp, Sb, Db, live + mkt(leg))
            rows.append(rec)
    R = pd.DataFrame(rows).drop(columns=["pp", "Sb", "Db"]); R.to_parquet(OUT / "reclear.parquet")
    print("rows", len(R), R.day.min(), R.day.max(), "selfcheck", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))
