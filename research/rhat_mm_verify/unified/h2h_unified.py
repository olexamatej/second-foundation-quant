"""Independent check of 1dc4ceb (unified: R_hat MM ladder centered at R_hat + alpha*q_live) vs the 8f4436b book
(market orders q_live = 0.64*S + 2*sh + 80*z*w, night 40*z) on released DA curves, own orders stripped.
q_live inputs come from the fresh harness base (/tmp/sf_r3x/fresh/h/base.parquet; S = pre-tilt live S_hat)."""
import importlib.util, json, subprocess
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "1dc4ceb:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = Path("/tmp/sf_mm/uni_rmm.py"); p.write_text(src)
sp = importlib.util.spec_from_file_location("uni_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT

df = rc.frame()
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

B = pd.read_parquet("/tmp/sf_r3x/fresh/h/base.parquet").set_index("t")
books, nets = rc.own_books(); cf = rc.curves()
MKT_B, MKT_S = 1200.0, -500.0
mkt = lambda q: [] if abs(q) < 0.1 else [("buy", MKT_B, q)] if q > 0 else [("sell", MKT_S, -q)]
scale = lambda o, a: [(sd, lim, v * a) for sd, lim, v in o if v * a >= 0.1]

def q_live(r, h, cap, dj=80.0, nj=40.0):
    if h < 6:
        q = nj * r.jz
    else:
        S = r.S if np.isfinite(r.S) else 0.0
        q = 0.025 * S / 0.039 + 2.0 * r.sh + dj * r.jz * r.jw
    return float(np.clip(q, -cap, cap))

rows = []
for day, f in sorted(cf.items()):
    if day < "2025-07-31" or day not in books:
        continue
    prods = json.loads(Path(f).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat) or not np.isfinite(r.rt):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        q0 = q_live(b, h, cap)
        uni = lambda a, c=cap, q=q0: rmm.convex_mm_ladder(r.r_hat + a * q, c, c, 10, rc.LO, rc.HI)
        C = {"CUR": mkt(q0), "OWN": live,
             "UNI.35": uni(0.35), "UNI.45": uni(0.45), "UNI.55": uni(0.55), "UNI.75": uni(0.75), "UNI1.0": uni(1.0),
             "UNI.55c120": uni(0.55, min(cap, 120.0)),
             "MM0": uni(0.0),
             "HALF.55": scale(mkt(q0), .5) + scale(uni(0.55), .5)}
        rr = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), y=b.y, qlive=q0)
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rr[n + "|q"], rr[n + "|cp"] = q, cp
        rows.append(rr)

R = pd.DataFrame(rows); R.to_parquet("/tmp/sf_mm/h2h3.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max())
