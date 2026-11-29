"""E3 step 1 (TUNING WINDOW ONLY, 2025-07-31..2026-04-25): checks + per-hour/block measurements.
- check: logged-book re-clear vs logged fills is done implicitly via d0 at cap 60 vs net_act (sign/size agreement).
- crowd MW per € Ŝ: OLS slope of decoded crowd net (r3_OOS hours.parquet, excl. us) on Ŝ, by hour.
- edge: sign(Ŝ)·(real − DA) €/MWh (signal), and re-cleared PnL per filled MWh at Q60-HB14.
- fill rate: |net| / ordered at Q60-HB14 (REPLAY) and logged filled/ordered (FILLS, hours with a logged book).
- marginal value: re-clear at caps 30/45/60/90/120, €/day per block and Δ€ per extra MW of cap.
Writes /tmp/r4_E3/measure_*.csv and prints tables."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import load, reclear, pnl, K, TUNE, BLKN, ROOT  # noqa: E402

recs, H = load()
m = ((H.day >= TUNE[0]) & (H.day <= TUNE[1])).to_numpy()
recs = [r for r, x in zip(recs, m) if x]; H = H[m].reset_index(drop=True)
nd = H.day.nunique()
print(f"TUNE hours {len(H)} days {nd}, hb-matched {H.hb.mean():.3f}, night rows {(H.hour < 6).sum()}")
# check: re-clear with the no-HB anchor d0 at 60 reproduces logged net on day-hours (where live was a 60 cap book)
n0, _, _ = reclear(recs, np.where(H.hour >= 6, 60.0, 0.0), anchor="d0")
dm = H.hour >= 6
print(f"check d0@60 vs logged net: median |Δ| {np.median(np.abs(n0[dm] - H.net_act[dm])):.3f} MW, share <0.5 MW {(np.abs(n0[dm] - H.net_act[dm]) < 0.5).mean():.3f}")

CAPS = (30.0, 45.0, 60.0, 90.0, 120.0)
res = {}
for c in CAPS:
    n, pc, q = reclear(recs, np.full(len(H), c))
    res[c] = (n, pc, q, pnl(H, n, pc))
n60, pc60, q60, p60 = res[60.0]
H["edge"] = np.sign(H.s) * (H.real - H.da)
H["absS"] = H.s.abs()
cr = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/hours.parquet")
cr["key"] = cr.day + "_" + cr.hour.astype(str)
H["crowd"] = (H.day + "_" + H.hour.astype(str)).map(cr.set_index("key").crowd)
# logged fill rate
L = {}
for line in open(ROOT / "runs/live/pnl.jsonl"):
    r = json.loads(line); L[r["day"]] = r
lf = {}
for d, r in L.items():
    for h in r["hours"]:
        a = lf.setdefault((d, int(h["hour"])), [0.0, 0.0]); a[0] += h["filled"]; a[1] += h["mw"]
H["log_fill"] = [lf[(d, h)][0] / lf[(d, h)][1] if (d, h) in lf and lf[(d, h)][1] > 0 else np.nan for d, h in zip(H.day, H.hour)]


def table(key):
    rows = []
    for g, x in H.groupby(key):
        i = x.index.to_numpy()
        cc = x.crowd.notna().to_numpy()
        sl = np.polyfit(x.s[cc], x.crowd[cc], 1)[0] if cc.sum() > 20 else np.nan
        row = dict(g=g, n_h=len(x), absS=x.absS.mean(), edge_sig=x.edge.mean(), crowd_per_S=sl,
                   fill_hb=np.abs(n60[i]).sum() / q60[i].sum(), fill_log=x.log_fill.mean(),
                   mwh_60=np.abs(n60[i]).sum() / nd, eur_per_mwh=p60[i].sum() / max(np.abs(n60[i]).sum(), 1e-9))
        for c in CAPS:
            row[f"pnl{int(c)}"] = res[c][3][i].sum() / nd
        for a, b in zip(CAPS[:-1], CAPS[1:]):
            row[f"mv{int(a)}_{int(b)}"] = (res[b][3][i].sum() - res[a][3][i].sum()) / nd / ((b - a) * len(x) / nd)
        rows.append(row)
    return pd.DataFrame(rows).set_index("g")


pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
for key, nm in (("blk", "block"), ("hour", "hour")):
    T = table(key)
    if key == "blk":
        T.index = [BLKN[i] for i in T.index]
    T.to_csv(f"/tmp/r4_E3/measure_{nm}.csv")
    print(f"\n== by {nm} (TUNE, €/day; mv = € per day per extra MW of cap per hour-slot; night rows = hypothetical, HB14 anchor) ==")
    print(T.round(2).to_string())
tot = {c: res[c][3][(H.hour >= 6).to_numpy()].sum() / nd for c in CAPS}
print("\nday-hours 06-23 total €/day by flat cap:", {int(c): round(v) for c, v in tot.items()})
