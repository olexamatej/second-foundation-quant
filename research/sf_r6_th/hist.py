"""History sign check (2023-07..2024-12): H13 book on Ŝ_rec + γ·thermal vs γ = 1, archive DA-curve re-clear (leaders60/bt.py engine).
thermal = fitted_slope(monthly cutoff) · archive_nuc_series() (bot/thermal_merit.py; cutoff = 1st gate of the month).
Run: .venv/bin/python -I research/sf_r6_th/hist.py > research/sf_r6_th/out_hist.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot import thermal_merit as tm  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

KREAL = 0.0195
rs.WEAK_S, rs.WEAK_OFF = 13.0, 10.0
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
rec = rec[rec.delivery_utc.dt.hour >= 6].reset_index(drop=True)  # live drops 00–05 UTC
archive = bk.newest_archive(bk.DEFAULT_HISTORY)
prices = bk.load_prices(archive).set_index("delivery_utc")
curves = load_curves(archive)
nuc = tm.archive_nuc_series().reindex(rec.delivery_utc).fillna(0.0).to_numpy()
mon = rec.delivery_utc.dt.strftime("%Y-%m")
slope = {}
for m in mon.unique():
    cut = pd.Timestamp(m + "-01", tz="UTC") - pd.Timedelta(hours=12)
    slope[m] = tm.fitted_slope(int(cut.value), v2.USE_EXTRAS)
th = mon.map(slope).to_numpy() * nuc
print("monthly slopes:", {k: round(v, 2) for k, v in slope.items()})
print(f"hours {len(rec)}, thermal!=0 hours {(th != 0).sum()}, mean thermal on those {th[th != 0].mean():+.2f}")


def run(sv):
    out = np.zeros(len(rec))
    for j, r in enumerate(rec.itertuples(index=False)):
        t = r.delivery_utc
        cv = curves.get(t)
        if cv is None or t not in prices.index or not np.isfinite(sv[j]) or sv[j] == 0:
            continue
        pr = prices.loc[t]
        if not np.isfinite(pr["realised"]):
            continue
        ob = rs.ladder(float(sv[j]), r.d_hat + r.shift, 60.0, 10, -500.0, 4000.0)
        if not ob:
            continue
        base, p, fills = clear_book(*cv, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[j] = net * (pr["realised"] - KREAL * net - (pr["da"] + (p - base)))
    return pd.Series(out, index=rec.delivery_utc)


def st(d):
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d))
    ex5 = d.drop(d.nlargest(5).index)
    mo = d.groupby(d.index.strftime("%Y-%m")).sum()
    return f"{d.mean():+7.1f}/d t {t:+5.2f} tot {d.sum()/1e3:+7.1f}k ex5 {ex5.sum()/1e3:+7.1f}k mo +{(mo > 0).sum()}/−{(mo < 0).sum()} nz {(d != 0).sum()}"


s0 = rec.s_hat.to_numpy()
ch = (th != 0)
idx = np.where(ch)[0]
base = run(s0 + th)
bd = base.groupby(base.index.floor("D")).sum()
print(f"base (γ=1) {bd.mean():+.0f}/d over {len(bd)} d")
for g in (0.0, 1.25, 1.5, 2.0):
    d = (run(s0 + g * th) - base)
    d = d.groupby(d.index.floor("D")).sum()
    print(f"γ {g:4.2f}: {st(d)}  | H1 2023-07..2024-03 {st(d[d.index < '2024-04-01'])} | H2 {st(d[d.index >= '2024-04-01'])}")
    d.to_frame("d").to_parquet(Path(__file__).resolve().parent / f"out/hist_g{g}.parquet")
