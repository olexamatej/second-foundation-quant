"""E4 pre-registered candidates (round4_E4.md §2) vs HB14 BASE, re-cleared on released curves [REPLAY].
  .venv/bin/python -I research/deep_audit/r4_E4/test.py
"""
import json, pickle, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE / "lib"))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from r8_common import biases  # noqa: E402

LO, HI = -500.0, 4000.0
KS = (0.0195, 0.0087, 0.028)
IS = ("2025-07-31", "2026-04-25"); HO = ("2026-04-26", "2026-08-29"); HOC = ("2026-04-26", "2026-06-12")
rs.WEAK_S = 13.0

R = pickle.load(open(ROOT / "research/deep_audit/r3_OOS/out/hours_base.pkl", "rb"))
cr = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/hours.parquet")
da = pd.Series(cr.da.to_numpy(), pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")).dropna()
dh = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
dh["t"] = pd.to_datetime(dh.delivery_utc, utc=True); dh = dh.drop_duplicates("t", keep="last").set_index("t").d_hat
res = (da - dh.reindex(da.index)).dropna()
BI = biases(res, sorted({r["day"] for r in R}))

def hb_anchor(r):
    B = BI[r["day"]]; t = r["t"]; d = r["d"]; x = dh.get(t, np.nan); h14 = B["h14"][r["hour"]]; g = B["g7"]
    if not (np.isfinite(x) and np.isfinite(g)):
        return d, "nodhat"
    if abs(d - x - g) < 1.0:
        return (d + (h14 - g) if np.isfinite(h14) else d), "shift"
    if np.isfinite(h14) and abs(d - x - h14) < 1.0:
        return d, "live_hb"
    return d, "other"

def books(s, a, h, cap):
    base = rs.ladder(s, a, cap, 10, LO, HI)
    eve, mor, buy = 16 <= h <= 23, 6 <= h <= 9, s > 0
    return {"BASE": base,
            "E4a": [(sd, p, v * 0.5) for sd, p, v in base] if (eve and buy) else base,
            "E4b": [] if (eve and buy) else base,
            "E4c": rs.ladder(s, a - 10.0, cap, 10, LO, HI) if (eve and buy) else base,
            "E4d": rs.ladder(s, a + 10.0, cap, 10, LO, HI) if (mor and buy) else base}

ARMS = ("BASE", "E4a", "E4b", "E4c", "E4d")
rows, kinds = [], {}
for r in R:
    s = float(r["s"])
    if not np.isfinite(s) or s == 0 or r["hour"] < 6:
        continue
    a, k = hb_anchor(r); kinds[k] = kinds.get(k, 0) + 1
    row = dict(t=r["t"], day=r["day"], hour=r["hour"], s=s)
    for cap in (60.0, 180.0):
        for arm, bk in books(s, a, r["hour"], cap).items():
            if bk:
                _, pc, fb = clear_book(r["p"], r["S"], r["D"], bk)
                net = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
            else:
                net, pc = 0.0, 0.0
            for K in KS:
                row[f"{arm}|{int(cap)}|{K}"] = net * (r["real"] - K * (net - r["net_act"]) - pc)
            row[f"{arm}|{int(cap)}|net"] = net
    rows.append(row)
H = pd.DataFrame(rows); H.to_parquet("/tmp/r4_E4/hourly.parquet")
print("anchor kinds", kinds, "hours", len(H), "days", H.day.nunique())

def hac_t(x):
    x = np.asarray(x, float); n = len(x)
    if n < 3: return np.nan
    L = int(np.floor(4 * (n / 100.0) ** (2 / 9))); e = x - x.mean(); g0 = e @ e / n
    v = g0 + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return x.mean() / np.sqrt(v / n) if v > 0 else np.nan

D = H.groupby("day")[[c for c in H.columns if "|" in c and not c.endswith("net")]].sum()
out = []
def P(s=""): out.append(s); print(s)
for cap in (60, 180):
    P(f"\n## book cap {cap}")
    for win, (a, b) in (("IS", IS), ("HOLDOUT", HO), ("HO-clean", HOC)):
        W = D[(D.index >= a) & (D.index <= b)]
        P(f"\n{win} {a}..{b} n {len(W)}  BASE {W[f'BASE|{cap}|0.0195'].mean():+,.0f} €/d")
        for arm in ARMS[1:]:
            x = W[f"{arm}|{cap}|0.0195"] - W[f"BASE|{cap}|0.0195"]
            mo = x.groupby(x.index.str[:7]).sum()
            oth = " ".join(f"K{K} {(W[f'{arm}|{cap}|{K}'] - W[f'BASE|{cap}|{K}']).mean():+.0f}" for K in KS[1:])
            P(f"  {arm}: Δ {x.mean():+7.0f} €/d  HAC t {hac_t(x):+5.2f}  ex-top5 {x.drop(x.nlargest(5).index).sum()/1e3:+7.1f}k  "
              f"days>0 {(x > 0).mean():.2f} (nz {(x[x.abs() > 1e-6] > 0).mean():.2f})  months " +
              " ".join(f"{m[2:]}{'+' if v > 0 else '-'}" for m, v in mo.items()) + f"  | {oth}")
# where does it come from: BASE €/MWh on evening buy hours by window
for win, (a, b) in (("IS", IS), ("HO", HO)):
    W = H[(H.day >= a) & (H.day <= b)]
    for lab, m in (("eve buy 16-23", (W.hour >= 16) & (W.s > 0)), ("eve sell 16-23", (W.hour >= 16) & (W.s < 0)),
                   ("morn buy 06-09", (W.hour <= 9) & (W.s > 0))):
        n = W.loc[m, "BASE|60|net"].abs().sum()
        P(f"BASE@60 {win} {lab}: {W.loc[m, 'BASE|60|0.0195'].sum() / W.day.nunique():+.0f} €/d, {W.loc[m, 'BASE|60|0.0195'].sum() / n if n else np.nan:+.1f} €/MWh, hours {int(m.sum())}")
Path("/tmp/r4_E4/test.txt").write_text("\n".join(out))
