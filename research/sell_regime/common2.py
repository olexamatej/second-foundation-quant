"""sell_regime v2 (refresh to 2027-12-10): shared loader.

Differences from common.py (v1, frozen at 2027-09-15):
  - r3 comes from the krejzac mirror CSV data/mirror/r3.csv (settled to 2027-12-10 11:00), not the stale /tmp snapshot;
  - the r3 proxy base is OUR ACTUAL FILLED NET q_us (team.net_energy_mwh), i.e. the real live book incl. the current
    master (2a9c2b4 ew5-nel-8-44, alpha 0.60), so no pre-tilt S is needed in r3;
  - HIST (2023-24 archive, r1, r2) keeps the v1 model book 0.641*S + 2*shape14 + 80*z*w / night 40*z; pre-tilt S for it
    comes from the v1 harness base /tmp/sell_regime/base.parquet (built from the stale /tmp/sf_r3x logs; only its
    pre-r3 part is used here, plus the r3 part for the MODEL-book side check to 2027-09-14).
Regime label and D-2 features: identical to common.py (krejzac definition, verified 988/988).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C1

ROOT, ev = C1.ROOT, C1.ev
TMP = Path("/tmp/sell_regime2"); TMP.mkdir(exist_ok=True)
MIRROR = ROOT / "data/mirror/r3.csv"
R3 = "2026-11-23"
SEEN_END = "2027-09-15"          # v1 grid was scored on data < this date; everything from here on is unseen by it

PER = [("HIST arch+r1+r2", "2023-01-01", R3),
       ("R3 all (live book)", R3, "9999"),
       ("R3 ..04-04", R3, "2027-04-05"),
       ("R3 04-05..06-30", "2027-04-05", "2027-07-01"),
       ("R3 OOS 07-01..12-10", "2027-07-01", "9999"),
       ("R3 UNSEEN 09-15..12-10", SEEN_END, "9999")]


def hourly(rebuild=False):
    f = TMP / "m.parquet"
    if f.exists() and not rebuild:
        return pd.read_parquet(f)
    import glob
    r3 = C1.vm_csv([MIRROR])
    m = pd.concat([ev.load_archive(), C1.vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))), r3],
                  ignore_index=True)
    m = m.dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
    full = m.groupby("day").y.count() == 24
    m = m[m.day.isin(full[full].index)].reset_index(drop=True)
    key = m.set_index(["day", "h"]).wmean
    z = {}
    for d in m.day.unique():
        prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = key.get((d, 0)), key.get((prev, 23))
        z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
    m["z"] = m.day.map(z)
    P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
    Rr = P.sub(P.mean(1), axis=0)
    SH = {}
    for d0 in pd.to_datetime(m.day.unique()):
        w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
        SH[d0] = w_.mean() if len(w_) >= 7 else None
    m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
                  else 0.0 for d, h in zip(m.day, m.h)]
    B = pd.read_parquet(C1.TMP / "base.parquet")[["t", "S"]].drop_duplicates("t", keep="last")
    m = m.merge(B, on="t", how="left"); m["hasS"] = m.S.notna()
    m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
    m.to_parquet(f)
    return m


daily, features = C1.daily, C1.features


def flags(D):
    """Frozen v1 grid S1..S4 (flags.py, d16d691) recomputed on the extended daily table, plus the v2 pre-registered S5.
    S5 (new, registered before scoring): spike at D-2 = max|spread| of day D-2 above the expanding 90th pct of max|spread|
    over days <= D-3 (min 120 d). Sell flag only (the v1 diag gave P(sell|spike) +0.05 over base in both HIST and R3)."""
    import ast
    src = (Path(__file__).resolve().parent / "flags.py").read_text()
    tree = ast.parse(src)
    ns = {"np": np, "pd": pd}
    exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef)], []), "flags_defs", "exec"), ns)
    F = features(D)
    ps, pb = ns["hmm_pred"](D.r)
    G = pd.DataFrame(index=D.index)
    G["S1_sell"], G["S1_buy"] = F.nsell3 >= 1, F.nbuy3 >= 1
    G["S2_sell"], G["S2_buy"] = F.nsell7 >= 3, F.nbuy7 >= 3
    G["S3_sell"], G["S3_buy"] = F.ms7 < 0, F.ms7 > 0
    dd = ps - pb; mu_, sd_ = dd.expanding(60).mean().shift(1), dd.expanding(60).std().shift(1)
    dev = (dd - mu_) / sd_
    G["S4_sell"], G["S4_buy"] = dev > 1, dev < -1
    thr = D.ymax.shift(3).expanding(120).quantile(0.9)
    G["S5_sell"], G["S5_buy"] = F.ymax_l2 > thr, pd.Series(False, index=D.index)
    G["p_sell"], G["p_buy"] = ps, pb
    G["sell"], G["buy"], G["r"] = D.sell, D.buy, D.r
    return G
